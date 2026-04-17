"""OpenAI LLM adapter — direct API calls without Model Broker."""
from __future__ import annotations

import json
import os
from typing import Any

import structlog
from openai import AsyncOpenAI

from reporting_agent.ports.llm_port import LlmPort, LlmResponse

logger = structlog.get_logger(__name__)


class OpenAiAdapter(LlmPort):
    """Direct OpenAI API adapter."""

    def __init__(self, *, model: str | None = None, api_key: str | None = None) -> None:
        self._model = model or os.getenv("LLM_MODEL", "gpt-4.1-mini")
        self._client = AsyncOpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        response_json_schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        # Structured JSON output
        if response_json_schema:
            kwargs["response_format"] = {"type": "json_object"}

        response = await self._client.chat.completions.create(**kwargs)

        choice = response.choices[0]
        usage = response.usage

        logger.info(
            "openai_response",
            model=response.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

        return LlmResponse(
            content=choice.message.content or "",
            model=response.model or self._model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
        )
