"""Pydantic schemas for API and LLM structured output."""
from __future__ import annotations

from pydantic import BaseModel


# ── API Request/Response ─────────────────────────────────

class ReportRequest(BaseModel):
    workflow_id: str
    assessment_id: str
    participant_id: str
    evaluation_id: str


class OptionExplanation(BaseModel):
    text: str
    explanation: str
    is_correct: bool


class QuestionFeedback(BaseModel):
    question_id: str
    question_type: str  # "structured" | "non_structured"
    score: float
    max_score: float
    is_correct: bool | None = None  # MCQ only
    feedback: str
    participant_answer: str = ""
    correct_answer: str | None = None
    model_answer: str | None = None
    option_explanations: dict[str, OptionExplanation] | None = None


class TopicGapAnalysis(BaseModel):
    weak_topics: list[str]
    strong_topics: list[str]
    recommendations: str


class ReportContent(BaseModel):
    total_score: float
    max_score: float
    per_question_feedback: list[QuestionFeedback]
    topic_gap_analysis: TopicGapAnalysis | None = None
    overall_summary: str


class ReportResponse(BaseModel):
    workflow_id: str
    participant_id: str
    report_id: str
    report_content: ReportContent


# ── LLM Structured Output ───────────────────────────────

class NonStructuredFeedbackResponse(BaseModel):
    """LLM output for non-structured question feedback."""
    feedback: str


class TopicGapLlmResponse(BaseModel):
    """LLM output for topic gap analysis."""
    weak_topics: list[str]
    strong_topics: list[str]
    recommendations: str
