"""Stub event adapter — records events in memory for testing."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from reporting_agent.ports.event_port import EventPort


@dataclass
class PublishedEvent:
    topic: str
    payload: dict[str, Any]


class StubEventAdapter(EventPort):
    def __init__(self) -> None:
        self.events: list[PublishedEvent] = []

    async def publish(self, *, topic: str, payload: dict[str, Any]) -> None:
        self.events.append(PublishedEvent(topic=topic, payload=payload))

    def get_events_by_topic(self, topic: str) -> list[PublishedEvent]:
        return [e for e in self.events if e.topic == topic]
