"""Configuration — environment variable loading."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ReportingConfig:
    llm_provider: str  # "stub" | "openai" | "gemini"
    llm_model: str
    assessment_adapter: str  # "stub" | "postgres"
    event_adapter: str       # "stub" | "pubsub"

    @classmethod
    def from_env(cls) -> ReportingConfig:
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "stub"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4.1-mini"),
            assessment_adapter=os.getenv("ASSESSMENT_ADAPTER", "stub"),
            event_adapter=os.getenv("EVENT_ADAPTER", "stub"),
        )
