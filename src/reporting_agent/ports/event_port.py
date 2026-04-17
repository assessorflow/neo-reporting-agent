"""EventPort — Pub/Sub event publishing.

Topics:
  assessorflow.reporting.complete  (Topic #19) — report done
  assessorflow.audit.decision      (Topic #21) — decision audit
  assessorflow.audit.token-usage   (Topic #22) — token tracking
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class EventPort(ABC):

    @abstractmethod
    async def publish(self, *, topic: str, payload: dict[str, Any]) -> None:
        """Publish a message with standard Pub/Sub envelope."""
