"""Pub/Sub event adapter — publish and subscribe to Google Cloud Pub/Sub.

Handles envelope wrapping (pubsub.md Section 5.1) and poll-based subscription.
Works with both the local Pub/Sub emulator (:18085) and production.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine

import structlog
from google.cloud import pubsub_v1

from reporting_agent.ports.event_port import EventPort

logger = structlog.get_logger(__name__)


class PubSubEventAdapter(EventPort):
    """Google Cloud Pub/Sub adapter with envelope wrapping and poll-based subscription."""

    def __init__(self) -> None:
        self._project_id = os.environ.get("PUBSUB_PROJECT_ID", "assessorflow-local")
        emulator = os.environ.get("PUBSUB_EMULATOR_HOST", "localhost:18085")
        if emulator:
            os.environ["PUBSUB_EMULATOR_HOST"] = emulator
        self._publisher = pubsub_v1.PublisherClient()
        self._subscriber = pubsub_v1.SubscriberClient()
        self._poll_tasks: list[asyncio.Task] = []

    async def publish(self, *, topic: str, payload: dict[str, Any]) -> None:
        """Publish with standard envelope wrapping."""
        topic_path = self._publisher.topic_path(self._project_id, topic)
        workflow_id = payload.get("workflow_id", "unknown")

        envelope = {
            "event_id": str(uuid.uuid4()),
            "event_type": topic.removeprefix("assessorflow."),
            "workflow_id": workflow_id,
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "source_agent": "evaluator-agent",
            "correlation_id": workflow_id,
            "payload": payload,
        }
        data = json.dumps(envelope).encode("utf-8")

        future = self._publisher.publish(
            topic_path, data=data,
            workflow_id=str(workflow_id),
            source_agent="evaluator-agent",
        )
        msg_id = await asyncio.to_thread(future.result, timeout=10)
        logger.info("pubsub_published", topic=topic, message_id=msg_id, workflow_id=workflow_id)

    async def subscribe_and_process(
        self,
        subscription: str,
        handler: Callable[[dict[str, Any]], Coroutine],
    ) -> None:
        """Poll-based subscription. Auto-creates topic + subscription if missing."""
        sub_path = self._subscriber.subscription_path(self._project_id, subscription)
        topic_name = subscription.removesuffix(".sub")
        topic_path = self._publisher.topic_path(self._project_id, topic_name)

        # Auto-create topic + subscription (fresh emulator)
        try:
            await asyncio.to_thread(self._publisher.create_topic, request={"name": topic_path})
        except Exception:
            pass
        try:
            await asyncio.to_thread(self._subscriber.create_subscription, request={"name": sub_path, "topic": topic_path})
        except Exception:
            pass

        logger.info("pubsub_subscribed", subscription=subscription)

        async def _poll_loop() -> None:
            from google.cloud.pubsub_v1 import types as pt
            logger.info("pubsub_poll_loop_started", subscription=subscription)

            while True:
                try:
                    response = await asyncio.to_thread(
                        self._subscriber.pull,
                        request=pt.PullRequest(subscription=sub_path, max_messages=1),
                        timeout=5.0,
                    )
                    for msg in response.received_messages:
                        # Skip stale messages (> 5 min old)
                        if msg.message.publish_time:
                            age = (datetime.now(timezone.utc) - msg.message.publish_time).total_seconds()
                            if age > 300:
                                self._subscriber.acknowledge(request={"subscription": sub_path, "ack_ids": [msg.ack_id]})
                                continue

                        raw = json.loads(msg.message.data.decode("utf-8"))
                        payload = raw.get("payload", raw)
                        logger.info("pubsub_received", subscription=subscription, workflow_id=payload.get("workflow_id", "?"))

                        try:
                            await handler(payload)
                            self._subscriber.acknowledge(request={"subscription": sub_path, "ack_ids": [msg.ack_id]})
                        except Exception:
                            logger.exception("pubsub_handler_error")
                            self._subscriber.acknowledge(request={"subscription": sub_path, "ack_ids": [msg.ack_id]})

                except Exception as exc:
                    if type(exc).__name__ not in ("DeadlineExceeded", "_InactiveRpcError"):
                        logger.warning("pubsub_poll_error", error=str(exc))

        task = asyncio.create_task(_poll_loop())
        self._poll_tasks.append(task)
