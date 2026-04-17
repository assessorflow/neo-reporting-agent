"""Stub assessment adapter — canned evaluation data for testing."""
from __future__ import annotations

import uuid
from typing import Any

from reporting_agent.ports.assessment_port import AssessmentPort


class StubAssessmentAdapter(AssessmentPort):
    """Returns configurable test data. Records reports for assertion."""

    def __init__(self) -> None:
        self.reports: list[dict[str, Any]] = []
        self._evaluation: dict[str, Any] = {
            "evaluation_id": "eval-001",
            "participant_id": "p-001",
            "submission_id": "sub-001",
            "total_score": 8.0,
            "max_score": 10.0,
            "question_results": [
                {
                    "question_id": "q-mcq-001",
                    "question_type": "structured",
                    "score": 2.0,
                    "max_score": 2.0,
                    "evaluation_method": "deterministic",
                    "participant_answer": "A",
                    "is_correct": True,
                },
                {
                    "question_id": "q-mcq-002",
                    "question_type": "structured",
                    "score": 0.0,
                    "max_score": 2.0,
                    "evaluation_method": "deterministic",
                    "participant_answer": "C",
                    "is_correct": False,
                },
                {
                    "question_id": "q-oe-001",
                    "question_type": "non_structured",
                    "score": 6.0,
                    "max_score": 6.0,
                    "evaluation_method": "llm_based",
                    "participant_answer": "TDD is Red-Green-Refactor: write failing test, make it pass, then improve code.",
                    "reasoning": "Strong understanding of TDD cycle with clear explanation.",
                },
            ],
        }
        self._questions: list[dict[str, Any]] = [
            {
                "question_id": "q-mcq-001",
                "question_type": "structured",
                "content": "What is the primary purpose of unit testing?",
                "structured_answer": "A",
                "metadata": {
                    "options": {"A": "Test individual components", "B": "Test full system", "C": "Deploy code", "D": "Write docs"},
                    "option_explanations": {
                        "A": {"text": "Test individual components", "is_correct": True, "explanation": "Correct. Unit testing isolates individual components."},
                        "B": {"text": "Test full system", "is_correct": False, "explanation": "This describes system testing, not unit testing."},
                    },
                    "topic": "Unit Testing",
                    "source_chunk_ids": ["chunk-101"],
                },
            },
            {
                "question_id": "q-mcq-002",
                "question_type": "structured",
                "content": "Which testing approach uses stubs for top-down testing?",
                "structured_answer": "B",
                "metadata": {
                    "options": {"A": "Bottom-Up", "B": "Top-Down", "C": "Big Bang", "D": "Hybrid"},
                    "option_explanations": {
                        "B": {"text": "Top-Down", "is_correct": True, "explanation": "Correct. Top-down testing uses stubs for lower modules."},
                        "C": {"text": "Big Bang", "is_correct": False, "explanation": "Big Bang integrates all at once, no stubs needed."},
                    },
                    "topic": "Integration Testing",
                    "source_chunk_ids": ["chunk-201"],
                },
            },
            {
                "question_id": "q-oe-001",
                "question_type": "non_structured",
                "content": "Explain the TDD Red-Green-Refactor cycle.",
                "non_structured_model_answer": "TDD follows: Red (write failing test), Green (write minimum code to pass), Refactor (improve code while keeping tests passing).",
                "metadata": {"topic": "TDD", "source_chunk_ids": ["chunk-301"]},
            },
        ]

    def set_evaluation(self, evaluation: dict[str, Any]) -> None:
        self._evaluation = evaluation

    def set_questions(self, questions: list[dict[str, Any]]) -> None:
        self._questions = questions

    async def get_evaluation(self, *, evaluation_id: str) -> dict[str, Any]:
        return self._evaluation

    async def get_approved_questions(self, *, assessment_id: str) -> list[dict[str, Any]]:
        return self._questions

    async def create_report(
        self, *, workflow_id: str, participant_id: str,
        assessment_id: str, evaluation_id: str,
        report_content: dict[str, Any],
    ) -> str:
        report_id = str(uuid.uuid4())
        self.reports.append({
            "report_id": report_id,
            "workflow_id": workflow_id,
            "participant_id": participant_id,
            "report_content": report_content,
        })
        return report_id
