"""Tests for ReportingService — full pipeline, events, audit."""
import pytest

from reporting_agent.api.schemas import ReportRequest
from reporting_agent.domain.service import (
    TOPIC_AUDIT_DECISION,
    TOPIC_AUDIT_TOKEN,
    TOPIC_REPORTING_COMPLETE,
)


class TestReportingService:

    @pytest.mark.asyncio
    async def test_full_report_pipeline(self, service, assessment):
        request = ReportRequest(
            workflow_id="wf-001", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        result = await service.generate_report(request)

        assert result.report_id
        assert result.report_content.total_score == 8.0
        assert result.report_content.max_score == 10.0
        assert len(result.report_content.per_question_feedback) == 3  # 2 MCQ + 1 OE
        assert result.report_content.overall_summary

    @pytest.mark.asyncio
    async def test_report_written_to_assessment_service(self, service, assessment):
        request = ReportRequest(
            workflow_id="wf-002", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        await service.generate_report(request)

        assert len(assessment.reports) == 1
        assert assessment.reports[0]["participant_id"] == "p-001"

    @pytest.mark.asyncio
    async def test_publishes_reporting_complete(self, service, events):
        request = ReportRequest(
            workflow_id="wf-003", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        await service.generate_report(request)

        complete_events = events.get_events_by_topic(TOPIC_REPORTING_COMPLETE)
        assert len(complete_events) == 1
        assert complete_events[0].payload["source_agent"] == "reporting-agent"
        assert complete_events[0].payload["status"] == "completed"

    @pytest.mark.asyncio
    async def test_publishes_audit_decision(self, service, events):
        request = ReportRequest(
            workflow_id="wf-004", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        await service.generate_report(request)

        audit_events = events.get_events_by_topic(TOPIC_AUDIT_DECISION)
        assert len(audit_events) == 1
        assert audit_events[0].payload["decision_type"] == "report_generation"

    @pytest.mark.asyncio
    async def test_publishes_token_usage(self, service, events):
        request = ReportRequest(
            workflow_id="wf-005", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        await service.generate_report(request)

        # Should have token usage for OE feedback LLM call + topic gap LLM call
        token_events = events.get_events_by_topic(TOPIC_AUDIT_TOKEN)
        assert len(token_events) >= 1

    @pytest.mark.asyncio
    async def test_overall_summary_includes_mcq_count(self, service):
        request = ReportRequest(
            workflow_id="wf-006", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        result = await service.generate_report(request)
        assert "MCQ:" in result.report_content.overall_summary

    @pytest.mark.asyncio
    async def test_mcq_feedback_zero_llm(self, service, llm):
        """MCQ feedback should not invoke LLM. Only OE + topic gap should."""
        request = ReportRequest(
            workflow_id="wf-007", assessment_id="test",
            participant_id="p-001", evaluation_id="eval-001",
        )
        await service.generate_report(request)

        # Default stub has 2 MCQ + 1 OE. LLM called for:
        # 1. OE feedback (1 call)
        # 2. Topic gap analysis (1 call, because 1 MCQ is wrong)
        assert llm.call_count == 2
