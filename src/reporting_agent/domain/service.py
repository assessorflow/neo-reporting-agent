"""ReportingService — orchestrates report generation pipeline.

Phase 11 flow:
  1. Fetch evaluation results (gRPC 2.6.4)
  2. Fetch approved questions (gRPC 2.4.3b)
  3. Generate per-question feedback (MCQ: zero LLM, OE: LLM)
  4. Generate topic gap analysis (MCQ aggregation: one LLM call)
  5. Build overall summary (deterministic)
  6. Write report (gRPC 2.7.1)
  7. Publish reporting.complete (Topic #19)
  8. Log audit (Topics #21, #22)
"""
from __future__ import annotations

from typing import Any

import structlog

from reporting_agent.api.schemas import (
    ReportContent,
    ReportRequest,
    ReportResponse,
)
from reporting_agent.domain.report_generator import ReportGenerator
from reporting_agent.domain.topic_gap_analyzer import TopicGapAnalyzer
from reporting_agent.ports.assessment_port import AssessmentPort
from reporting_agent.ports.event_port import EventPort
from reporting_agent.ports.llm_port import LlmResponse

logger = structlog.get_logger(__name__)

TOPIC_REPORTING_COMPLETE = "assessorflow.reporting.complete"
TOPIC_AUDIT_DECISION = "assessorflow.audit.decision"
TOPIC_AUDIT_TOKEN = "assessorflow.audit.token-usage"


class ReportingService:
    """Core service — generates per-participant reports."""

    def __init__(
        self,
        *,
        assessment: AssessmentPort,
        report_generator: ReportGenerator,
        topic_gap_analyzer: TopicGapAnalyzer,
        events: EventPort,
    ) -> None:
        self._assessment = assessment
        self._report_generator = report_generator
        self._topic_gap_analyzer = topic_gap_analyzer
        self._events = events

    async def generate_report(self, request: ReportRequest) -> ReportResponse:
        """Generate a participant report.

        Flow:
          1. Fetch evaluation (scores, per-question details)
          2. Fetch approved questions (model answers, option_explanations)
          3. Match questions to results
          4. Generate per-question feedback (MCQ: ADR-44, OE: LLM)
          5. Generate topic gap analysis (MCQ: LLM, one call)
          6. Build overall summary (deterministic)
          7. Write report to Assessment Submission Service
          8. Publish reporting.complete + audit events
        """
        logger.info("report_generation_started",
                     workflow_id=request.workflow_id,
                     participant_id=request.participant_id,
                     evaluation_id=request.evaluation_id)

        # Step 1: Fetch evaluation results (gRPC 2.6.4)
        evaluation = await self._assessment.get_evaluation(
            evaluation_id=request.evaluation_id,
        )
        question_results = evaluation.get("question_results", [])

        # Step 2: Fetch approved questions (gRPC 2.4.3b)
        questions = await self._assessment.get_approved_questions(
            assessment_id=request.assessment_id,
        )
        question_map = {q.get("question_id"): q for q in questions}

        # Step 3-4: Generate per-question feedback
        all_feedback = []
        llm_responses: list[LlmResponse] = []

        for qr in question_results:
            q_id = qr.get("question_id", "unknown")
            question = question_map.get(q_id, {"question_id": q_id, "question_type": "non_structured"})

            feedback, llm_resp = await self._report_generator.generate_feedback(
                question=question,
                question_result=qr,
            )
            all_feedback.append(feedback)
            if llm_resp:
                llm_responses.append(llm_resp)

        # Step 5: Topic gap analysis (MCQ aggregation)
        topic_gap, gap_llm_resp = await self._topic_gap_analyzer.analyze(
            questions=questions,
            question_results=question_results,
        )
        if gap_llm_resp:
            llm_responses.append(gap_llm_resp)

        # Step 6: Build overall summary (deterministic)
        total_score = evaluation.get("total_score", 0)
        max_score = evaluation.get("max_score", 0)
        overall_summary = self._build_overall_summary(
            total_score=total_score,
            max_score=max_score,
            feedback_list=all_feedback,
            topic_gap=topic_gap,
        )

        report_content = ReportContent(
            total_score=total_score,
            max_score=max_score,
            per_question_feedback=all_feedback,
            topic_gap_analysis=topic_gap,
            overall_summary=overall_summary,
        )

        # Step 7: Write report (gRPC 2.7.1)
        report_id = await self._assessment.create_report(
            workflow_id=request.workflow_id,
            participant_id=request.participant_id,
            assessment_id=request.assessment_id,
            evaluation_id=request.evaluation_id,
            report_content=report_content.model_dump(),
        )

        logger.info("report_created",
                     workflow_id=request.workflow_id,
                     report_id=report_id,
                     total_score=total_score, max_score=max_score)

        # Step 8a: Publish reporting.complete (Topic #19)
        await self._events.publish(
            topic=TOPIC_REPORTING_COMPLETE,
            payload={
                "workflow_id": request.workflow_id,
                "assessment_id": request.assessment_id,
                "participant_id": request.participant_id,
                "report_id": report_id,
                "source_agent": "reporting-agent",
                "status": "completed",
                "reason_code": "REPORT_GENERATED",
            },
        )

        # Step 8b: Audit decision (Topic #21, fire-and-forget)
        await self._log_audit_decision(request, report_id, report_content, llm_responses)

        # Step 8c: Token tracking (Topic #22)
        for resp in llm_responses:
            await self._log_token_usage(request.workflow_id, resp)

        return ReportResponse(
            workflow_id=request.workflow_id,
            participant_id=request.participant_id,
            report_id=report_id,
            report_content=report_content,
        )

    @staticmethod
    def _build_overall_summary(
        *, total_score: float, max_score: float,
        feedback_list: list, topic_gap: Any,
    ) -> str:
        """Build overall summary — deterministic, zero LLM."""
        pct = int(total_score / max_score * 100) if max_score > 0 else 0
        parts = [f"You scored {total_score}/{max_score} ({pct}%)."]

        mcq_correct = sum(1 for f in feedback_list if f.question_type == "structured" and f.is_correct)
        mcq_total = sum(1 for f in feedback_list if f.question_type == "structured")
        if mcq_total > 0:
            parts.append(f"MCQ: {mcq_correct}/{mcq_total} correct.")

        if topic_gap:
            if topic_gap.strong_topics:
                parts.append(f"Strong in: {', '.join(topic_gap.strong_topics[:3])}.")
            if topic_gap.weak_topics:
                parts.append(f"Areas for improvement: {', '.join(topic_gap.weak_topics[:3])}.")

        return " ".join(parts)

    async def _log_audit_decision(
        self, request: ReportRequest, report_id: str,
        content: ReportContent, llm_responses: list[LlmResponse],
    ) -> None:
        try:
            await self._events.publish(
                topic=TOPIC_AUDIT_DECISION,
                payload={
                    "workflow_id": request.workflow_id,
                    "agent_name": "reporting-agent",
                    "decision_type": "report_generation",
                    "input_summary": {
                        "phase": "Phase 11: Reporting",
                        "participant_id": request.participant_id,
                        "evaluation_id": request.evaluation_id,
                    },
                    "output_summary": {
                        "report_id": report_id,
                        "total_score": content.total_score,
                        "max_score": content.max_score,
                        "feedback_count": len(content.per_question_feedback),
                    },
                    "prompt_version": self._report_generator.prompt_version,
                    "model_id": llm_responses[0].model if llm_responses else "deterministic",
                    "confidence_score": None,
                },
            )
        except Exception:
            logger.warning("audit_decision_failed", workflow_id=request.workflow_id)

    async def _log_token_usage(self, workflow_id: str, resp: LlmResponse) -> None:
        try:
            await self._events.publish(
                topic=TOPIC_AUDIT_TOKEN,
                payload={
                    "workflow_id": workflow_id,
                    "agent_name": "reporting-agent",
                    "model_id": resp.model,
                    "prompt_tokens": resp.prompt_tokens,
                    "completion_tokens": resp.completion_tokens,
                    "total_tokens": resp.total_tokens,
                    "estimated_cost_usd": resp.cost_usd,
                    "prompt_version": self._report_generator.prompt_version,
                },
            )
        except Exception:
            logger.warning("audit_token_failed", workflow_id=workflow_id)
