"""Tests for per-question feedback generation."""
import pytest


class TestMcqFeedback:
    """MCQ feedback — zero LLM, uses pre-generated option_explanations (ADR-44)."""

    @pytest.mark.asyncio
    async def test_correct_mcq_feedback(self, report_generator, llm):
        question = {
            "question_id": "q-001", "question_type": "structured",
            "structured_answer": "A",
            "metadata": {
                "option_explanations": {
                    "A": {"text": "Correct option", "is_correct": True, "explanation": "This is right."},
                    "B": {"text": "Wrong option", "is_correct": False, "explanation": "This is wrong."},
                },
            },
        }
        result = {"question_id": "q-001", "score": 2.0, "max_score": 2.0, "participant_answer": "A", "is_correct": True}

        feedback, llm_resp = await report_generator.generate_feedback(question=question, question_result=result)

        assert feedback.is_correct is True
        assert "Correct" in feedback.feedback
        assert llm_resp is None  # Zero LLM calls
        assert llm.call_count == 0

    @pytest.mark.asyncio
    async def test_incorrect_mcq_feedback(self, report_generator, llm):
        question = {
            "question_id": "q-002", "question_type": "structured",
            "structured_answer": "B",
            "metadata": {
                "option_explanations": {
                    "A": {"text": "Wrong", "is_correct": False, "explanation": "Not correct."},
                    "B": {"text": "Right", "is_correct": True, "explanation": "This is correct."},
                },
            },
        }
        result = {"question_id": "q-002", "score": 0.0, "max_score": 2.0, "participant_answer": "A", "is_correct": False}

        feedback, llm_resp = await report_generator.generate_feedback(question=question, question_result=result)

        assert feedback.is_correct is False
        assert "Incorrect" in feedback.feedback
        assert "correct answer is B" in feedback.feedback
        assert llm.call_count == 0

    @pytest.mark.asyncio
    async def test_mcq_derives_is_correct_from_score(self, report_generator):
        """If is_correct not set, derive from score == max_score."""
        question = {
            "question_id": "q-003", "question_type": "structured",
            "structured_answer": "C", "metadata": {"option_explanations": {}},
        }
        result = {"question_id": "q-003", "score": 2.0, "max_score": 2.0, "participant_answer": "C"}

        feedback, _ = await report_generator.generate_feedback(question=question, question_result=result)
        assert feedback.is_correct is True


class TestNonStructuredFeedback:
    """Non-structured feedback — one LLM call per question."""

    @pytest.mark.asyncio
    async def test_oe_feedback_calls_llm(self, report_generator, llm):
        question = {
            "question_id": "q-oe", "question_type": "non_structured",
            "content": "Explain TDD.", "non_structured_model_answer": "Red-Green-Refactor.",
        }
        result = {"question_id": "q-oe", "score": 7.0, "max_score": 10.0, "participant_answer": "Write test first."}

        feedback, llm_resp = await report_generator.generate_feedback(question=question, question_result=result)

        assert llm.call_count == 1
        assert llm_resp is not None
        assert feedback.question_type == "non_structured"
        assert feedback.feedback  # Non-empty

    @pytest.mark.asyncio
    async def test_oe_feedback_includes_model_answer(self, report_generator):
        question = {
            "question_id": "q-oe", "question_type": "non_structured",
            "content": "Explain X.", "non_structured_model_answer": "The model answer.",
        }
        result = {"question_id": "q-oe", "score": 5.0, "max_score": 10.0, "participant_answer": "My answer."}

        feedback, _ = await report_generator.generate_feedback(question=question, question_result=result)
        assert feedback.model_answer == "The model answer."
