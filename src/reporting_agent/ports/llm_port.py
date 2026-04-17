"""LlmPort — abstract interface for LLM inference (direct, no Model Broker)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LlmResponse:
    """Standardised response from any LLM provider."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

    @property
    def cost_usd(self) -> float:
        rates: dict[str, tuple[float, float]] = {
            "gpt-4.1": (2.00, 8.00),
            "gpt-4.1-mini": (0.40, 1.60),
            "gpt-4o": (2.50, 10.00),
            "gpt-4o-mini": (0.15, 0.60),
            "gemini-2.0-flash": (0.10, 0.40),
            "gemini-2.5-flash": (0.15, 0.60),
        }
        for key, (inp, out) in rates.items():
            if key in self.model:
                return self.prompt_tokens / 1e6 * inp + self.completion_tokens / 1e6 * out
        return 0.0


class LlmPort(ABC):
    """Port for LLM inference."""

    @abstractmethod
    async def generate(
        self, *, prompt: str, system_prompt: str | None = None,
        temperature: float = 0.3, max_tokens: int = 2048,
        response_json_schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        """Generate a completion. Returns LlmResponse with content and token counts."""
