"""ReportGenerator — per-question feedback generation.

MCQ feedback: zero LLM calls (ADR-44, pre-generated option_explanations).
Non-structured feedback: one LLM call per question (CHEAP tier).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import structlog
import yaml

from reporting_agent.api.schemas import (
    NonStructuredFeedbackResponse,
    OptionExplanation,
    QuestionFeedback,
)
from reporting_agent.ports.llm_port import LlmPort, LlmResponse

logger = structlog.get_logger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "generate_report.yaml"


def _load_prompt_template() -> tuple[str, str]:
    raw = _PROMPT_PATH.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    if len(parts) >= 3:
        meta = yaml.safe_load(parts[1])
        body = parts[2].strip()
        version = meta.get("version", "1")
    else:
        body, version = raw.strip(), "1"
    return body, f"reporting/generate_report@v{version}"


class ReportGenerator:
    """Generates per-question feedback for a participant."""

    def __init__(self, *, llm: LlmPort) -> None:
        self._llm = llm
        self._template, self._prompt_version = _load_prompt_template()

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    async def generate_feedback(
        self,
        *,
        question: dict[str, Any],
        question_result: dict[str, Any],
    ) -> tuple[QuestionFeedback, LlmResponse | None]:
        """Generate feedback for a single question.

        MCQ: uses pre-generated option_explanations (zero LLM).
        Non-structured: calls LLM for constructive feedback.

        Returns: (QuestionFeedback, LlmResponse or None).
        """
        q_type = question.get("question_type", "non_structured")

        if q_type == "structured":
            return self._generate_mcq_feedback(question, question_result), None
        else:
            return await self._generate_non_structured_feedback(question, question_result)

    def _generate_mcq_feedback(
        self, question: dict[str, Any], question_result: dict[str, Any],
    ) -> QuestionFeedback:
        """MCQ feedback from pre-generated option_explanations (ADR-44). Zero LLM."""
        metadata = question.get("metadata") or {}
        option_explanations_raw = metadata.get("option_explanations") or {}
        correct_answer = question.get("structured_answer") or question.get("correct_answer", "")
        participant_answer = question_result.get("participant_answer", "")
        is_correct = question_result.get("is_correct", False)

        # If is_correct not explicitly set, derive from score
        if not is_correct and question_result.get("score", 0) >= question_result.get("max_score", 1):
            is_correct = True

        # Build typed option explanations
        option_explanations = {
            key: OptionExplanation(
                text=val.get("text", ""),
                explanation=val.get("explanation", ""),
                is_correct=val.get("is_correct", False),
            )
            for key, val in option_explanations_raw.items()
        }

        # Build feedback text
        if is_correct:
            correct_expl = option_explanations_raw.get(correct_answer, {}).get("explanation", "Correct.")
            feedback = f"Correct. {correct_expl}"
        else:
            wrong_expl = option_explanations_raw.get(participant_answer, {}).get("explanation", "This option is incorrect.")
            correct_expl = option_explanations_raw.get(correct_answer, {}).get("explanation", "")
            feedback = (
                f"Incorrect. You selected {participant_answer}: {wrong_expl} "
                f"The correct answer is {correct_answer}: {correct_expl}"
            )

        logger.info("mcq_feedback_generated", question_id=question.get("question_id"), is_correct=is_correct, llm_calls=0)

        return QuestionFeedback(
            question_id=question.get("question_id", "unknown"),
            question_type="structured",
            score=question_result.get("score", 0),
            max_score=question_result.get("max_score", 0),
            is_correct=is_correct,
            feedback=feedback,
            participant_answer=participant_answer,
            correct_answer=correct_answer,
            option_explanations=option_explanations if option_explanations else None,
        )

    async def _generate_non_structured_feedback(
        self, question: dict[str, Any], question_result: dict[str, Any],
    ) -> tuple[QuestionFeedback, LlmResponse | None]:
        """Non-structured feedback via LLM. One call per question."""
        prompt = self._template.format(
            question_text=question.get("content", question.get("question_text", "")),
            model_answer=question.get("non_structured_model_answer", question.get("model_answer", "")),
            participant_answer=question_result.get("participant_answer", ""),
            score=question_result.get("score", 0),
            max_score=question_result.get("max_score", 0),
            evaluation_reasoning=question_result.get("evaluation_reasoning", question_result.get("reasoning", "")),
        )

        feedback_text = "Unable to generate feedback."
        llm_resp = None

        try:
            llm_resp = await self._llm.generate(
                prompt=prompt,
                temperature=0.5,
                max_tokens=512,
                response_json_schema=NonStructuredFeedbackResponse.model_json_schema(),
            )
            parsed = NonStructuredFeedbackResponse.model_validate_json(llm_resp.content)
            feedback_text = parsed.feedback
        except Exception:
            logger.warning("non_structured_feedback_failed", question_id=question.get("question_id"), exc_info=True)

        logger.info("non_structured_feedback_generated", question_id=question.get("question_id"), llm_calls=1)

        return QuestionFeedback(
            question_id=question.get("question_id", "unknown"),
            question_type="non_structured",
            score=question_result.get("score", 0),
            max_score=question_result.get("max_score", 0),
            feedback=feedback_text,
            participant_answer=question_result.get("participant_answer", ""),
            model_answer=question.get("non_structured_model_answer", question.get("model_answer")),
        ), llm_resp
