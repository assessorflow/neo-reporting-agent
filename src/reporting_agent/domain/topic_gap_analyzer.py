"""TopicGapAnalyzer — MCQ wrong-answer aggregation and topic gap analysis.

Groups incorrect MCQ answers by topic and calls LLM once per participant
to produce weak/strong topic lists + recommendations.

Returns None if the assessment has no MCQ questions.
If all MCQ are correct, returns a static result (zero LLM).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import structlog
import yaml

from reporting_agent.api.schemas import TopicGapAnalysis, TopicGapLlmResponse
from reporting_agent.ports.llm_port import LlmPort, LlmResponse

logger = structlog.get_logger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "topic_gap_analysis.yaml"


def _load_prompt_template() -> tuple[str, str]:
    raw = _PROMPT_PATH.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    if len(parts) >= 3:
        meta = yaml.safe_load(parts[1])
        body = parts[2].strip()
        version = meta.get("version", "1")
    else:
        body, version = raw.strip(), "1"
    return body, f"reporting/topic_gap_analysis@v{version}"


class TopicGapAnalyzer:
    """Analyses MCQ performance to identify topic gaps."""

    def __init__(self, *, llm: LlmPort) -> None:
        self._llm = llm
        self._template, self._prompt_version = _load_prompt_template()

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    async def analyze(
        self,
        *,
        questions: list[dict[str, Any]],
        question_results: list[dict[str, Any]],
    ) -> tuple[TopicGapAnalysis | None, LlmResponse | None]:
        """Analyse MCQ performance. Returns (analysis, llm_response).

        Returns None if no MCQ questions exist.
        Returns static result (no LLM) if all MCQ are correct.
        """
        # Filter to MCQ only
        result_map = {r.get("question_id"): r for r in question_results}
        mcq_questions = [q for q in questions if q.get("question_type") == "structured"]

        if not mcq_questions:
            return None, None

        # Build per-topic wrong answers
        wrong_by_topic: dict[str, int] = {}
        all_topics: set[str] = set()
        total_correct = 0
        total_incorrect = 0

        for q in mcq_questions:
            topic = (q.get("metadata") or {}).get("topic", q.get("topic", "General"))
            all_topics.add(topic)
            qr = result_map.get(q.get("question_id"))
            if not qr:
                continue
            is_correct = qr.get("is_correct", qr.get("score", 0) >= qr.get("max_score", 1))
            if is_correct:
                total_correct += 1
            else:
                total_incorrect += 1
                wrong_by_topic[topic] = wrong_by_topic.get(topic, 0) + 1

        # All correct — no LLM needed
        if total_incorrect == 0:
            logger.info("topic_gap_all_correct", mcq_count=len(mcq_questions))
            return TopicGapAnalysis(
                weak_topics=[],
                strong_topics=sorted(all_topics),
                recommendations="Excellent performance across all topics. Continue with advanced material.",
            ), None

        # Call LLM for analysis
        wrong_summary = "\n".join(f"- {topic}: {count} wrong" for topic, count in wrong_by_topic.items())
        prompt = self._template.format(
            wrong_answers_by_topic=wrong_summary,
            total_questions=len(mcq_questions),
            total_correct=total_correct,
            total_incorrect=total_incorrect,
        )

        try:
            llm_resp = await self._llm.generate(
                prompt=prompt,
                temperature=0.3,
                max_tokens=1024,
                response_json_schema=TopicGapLlmResponse.model_json_schema(),
            )
            parsed = TopicGapLlmResponse.model_validate_json(llm_resp.content)
            logger.info("topic_gap_analyzed", weak=parsed.weak_topics, strong=parsed.strong_topics, llm_calls=1)
            return TopicGapAnalysis(
                weak_topics=parsed.weak_topics,
                strong_topics=parsed.strong_topics,
                recommendations=parsed.recommendations,
            ), llm_resp
        except Exception:
            logger.warning("topic_gap_analysis_failed", exc_info=True)
            # Fallback: derive from wrong_by_topic
            weak = sorted(wrong_by_topic.keys())
            strong = sorted(all_topics - set(weak))
            return TopicGapAnalysis(
                weak_topics=weak,
                strong_topics=strong,
                recommendations=f"Focus on: {', '.join(weak)}. Review related material.",
            ), None
