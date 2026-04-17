"""Stub LLM adapter — returns canned responses for testing."""
from __future__ import annotations

import json
from typing import Any

from reporting_agent.ports.llm_port import LlmPort, LlmResponse


class StubLlmAdapter(LlmPort):
    """Returns configurable canned responses. Tracks call count for assertions."""

    def __init__(self) -> None:
        self.call_count = 0
        self.calls: list[dict[str, Any]] = []

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        response_json_schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.call_count += 1
        self.calls.append({"prompt": prompt, "schema": response_json_schema})

        # Route response based on prompt content
        if "wrong answers by topic" in prompt.lower():
            content = json.dumps({
                "weak_topics": ["Integration Testing"],
                "strong_topics": ["Unit Testing"],
                "recommendations": "Review integration testing concepts and top-down/bottom-up approaches.",
            })
        elif "feedback" in prompt.lower() or "participant answer" in prompt.lower():
            content = json.dumps({"feedback": "Good attempt. Review the model answer for additional details."})
        else:
            content = json.dumps({"score": 7.0, "reasoning": "Stub response."})

        return LlmResponse(
            content=content,
            model="stub",
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
        )
