"""AssessmentPort — interface for Assessment Submission Service.

gRPC endpoints:
  2.6.4  GetEvaluation — read evaluation + per-question details
  2.4.3b GetApprovedQuestionsWithAnswers — read questions with model answers
  2.7.1  CreateReport — write participant report
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class AssessmentPort(ABC):

    @abstractmethod
    async def get_evaluation(self, *, evaluation_id: str) -> dict[str, Any]:
        """Get evaluation with per-question details (gRPC 2.6.4).

        Returns: evaluation_id, participant_id, submission_id, total_score,
                 max_score, question_results[{question_id, score, max_score,
                 reasoning, evaluation_method, participant_answer, is_correct}].
        """

    @abstractmethod
    async def get_approved_questions(self, *, assessment_id: str) -> list[dict[str, Any]]:
        """Get approved questions with model answers (gRPC 2.4.3b).

        Returns: list of {question_id, question_type, content, structured_answer,
                 non_structured_model_answer, metadata{options, option_explanations,
                 source_chunk_ids, topic}}.
        """

    @abstractmethod
    async def create_report(
        self, *, workflow_id: str, participant_id: str,
        assessment_id: str, evaluation_id: str,
        report_content: dict[str, Any],
    ) -> str:
        """Write participant report (gRPC 2.7.1). Returns report_id."""
