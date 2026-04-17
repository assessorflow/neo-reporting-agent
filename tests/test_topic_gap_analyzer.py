"""Tests for topic gap analysis."""
import pytest

from reporting_agent.domain.topic_gap_analyzer import TopicGapAnalyzer


class TestTopicGapAnalyzer:

    @pytest.mark.asyncio
    async def test_no_mcq_returns_none(self, topic_gap_analyzer):
        """No MCQ questions → no topic gap analysis."""
        questions = [{"question_id": "q1", "question_type": "non_structured"}]
        results = [{"question_id": "q1", "score": 5.0, "max_score": 10.0}]

        analysis, llm_resp = await topic_gap_analyzer.analyze(questions=questions, question_results=results)

        assert analysis is None
        assert llm_resp is None

    @pytest.mark.asyncio
    async def test_all_correct_no_llm(self, topic_gap_analyzer, llm):
        """All MCQ correct → static result, zero LLM calls."""
        questions = [
            {"question_id": "q1", "question_type": "structured", "metadata": {"topic": "Testing"}},
            {"question_id": "q2", "question_type": "structured", "metadata": {"topic": "TDD"}},
        ]
        results = [
            {"question_id": "q1", "score": 2.0, "max_score": 2.0, "is_correct": True},
            {"question_id": "q2", "score": 2.0, "max_score": 2.0, "is_correct": True},
        ]

        analysis, llm_resp = await topic_gap_analyzer.analyze(questions=questions, question_results=results)

        assert analysis is not None
        assert analysis.weak_topics == []
        assert "TDD" in analysis.strong_topics or "Testing" in analysis.strong_topics
        assert llm.call_count == 0

    @pytest.mark.asyncio
    async def test_wrong_answers_calls_llm(self, topic_gap_analyzer, llm):
        """Wrong MCQ → LLM called for analysis."""
        questions = [
            {"question_id": "q1", "question_type": "structured", "metadata": {"topic": "Unit Testing"}},
            {"question_id": "q2", "question_type": "structured", "metadata": {"topic": "Integration Testing"}},
        ]
        results = [
            {"question_id": "q1", "score": 2.0, "max_score": 2.0, "is_correct": True},
            {"question_id": "q2", "score": 0.0, "max_score": 2.0, "is_correct": False},
        ]

        analysis, llm_resp = await topic_gap_analyzer.analyze(questions=questions, question_results=results)

        assert analysis is not None
        assert llm.call_count == 1
        assert llm_resp is not None

    @pytest.mark.asyncio
    async def test_derives_is_correct_from_score(self, topic_gap_analyzer, llm):
        """If is_correct not set, derive from score >= max_score."""
        questions = [
            {"question_id": "q1", "question_type": "structured", "metadata": {"topic": "Testing"}},
        ]
        results = [
            {"question_id": "q1", "score": 0.0, "max_score": 2.0},  # No is_correct field
        ]

        analysis, _ = await topic_gap_analyzer.analyze(questions=questions, question_results=results)

        assert analysis is not None
        assert llm.call_count == 1  # Wrong answer → LLM called
