"""Gemini LLM adapter — direct Google Generative AI calls."""
from __future__ import annotations

import json
import os
from typing import Any

import structlog
from google import genai
from google.genai import types

from reporting_agent.ports.llm_port import LlmPort, LlmResponse

logger = structlog.get_logger(__name__)


class GeminiAdapter(LlmPort):
    """Direct Google Gemini API adapter."""

    def __init__(self, *, model: str | None = None, api_key: str | None = None) -> None:
        self._model = model or os.getenv("LLM_MODEL", "gemini-2.0-flash")
        self._client = genai.Client(api_key=api_key or os.getenv("GOOGLE_AI_API_KEY"))

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        response_json_schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        )

        if system_prompt:
            config.system_instruction = system_prompt

        if response_json_schema:
            config.response_mime_type = "application/json"

        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=prompt,
            config=config,
        )

        # Extract token counts
        usage = response.usage_metadata
        prompt_tokens = usage.prompt_token_count if usage else 0
        completion_tokens = usage.candidates_token_count if usage else 0

        logger.info(
            "gemini_response",
            model=self._model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

        return LlmResponse(
            content=response.text or "",
            model=self._model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )
