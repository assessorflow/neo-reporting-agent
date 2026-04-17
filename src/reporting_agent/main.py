"""FastAPI entry point for the Reporting Agent (#9).

Phase 11: per-participant feedback report generation.
Subscribes to assessorflow.reporting.trigger in event-driven mode.
"""
from __future__ import annotations

import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from reporting_agent.api.routes import router
from reporting_agent.api.schemas import ReportRequest
from reporting_agent.config import ReportingConfig
from reporting_agent.domain.report_generator import ReportGenerator
from reporting_agent.domain.topic_gap_analyzer import TopicGapAnalyzer
from reporting_agent.domain.service import ReportingService

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
)

logger = structlog.get_logger(__name__)


def _build_service(config: ReportingConfig):
    """Wire adapters based on config. Returns (service, events)."""

    # LLM adapter
    if config.llm_provider == "openai":
        from reporting_agent.adapters.llm_openai import OpenAiAdapter
        llm = OpenAiAdapter(model=config.llm_model)
    elif config.llm_provider == "gemini":
        from reporting_agent.adapters.llm_gemini import GeminiAdapter
        llm = GeminiAdapter(model=config.llm_model)
    else:
        from reporting_agent.adapters.llm_stub import StubLlmAdapter
        llm = StubLlmAdapter()

    # Assessment adapter
    from reporting_agent.adapters.assessment_stub import StubAssessmentAdapter
    assessment = StubAssessmentAdapter()

    # Event adapter
    if config.event_adapter in ("pubsub", "emulator"):
        from reporting_agent.adapters.event_pubsub import PubSubEventAdapter
        events = PubSubEventAdapter()
    else:
        from reporting_agent.adapters.event_stub import StubEventAdapter
        events = StubEventAdapter()

    # Wire domain services
    report_generator = ReportGenerator(llm=llm)
    topic_gap_analyzer = TopicGapAnalyzer(llm=llm)

    service = ReportingService(
        assessment=assessment,
        report_generator=report_generator,
        topic_gap_analyzer=topic_gap_analyzer,
        events=events,
    )

    return service, events


def create_app() -> FastAPI:
    config = ReportingConfig.from_env()
    logger.info("starting_reporting_agent", config=config)
    service, events = _build_service(config)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if config.event_adapter in ("pubsub", "emulator"):
            from reporting_agent.adapters.event_pubsub import PubSubEventAdapter
            if isinstance(events, PubSubEventAdapter):
                async def handle_trigger(payload: dict) -> None:
                    import traceback as tb
                    try:
                        wf_id = payload.get("workflow_id", "unknown")
                        structlog.contextvars.clear_contextvars()
                        structlog.contextvars.bind_contextvars(workflow_id=wf_id)
                        logger.info("reporting_trigger_received", payload_keys=list(payload.keys()))

                        request = ReportRequest(
                            workflow_id=wf_id,
                            assessment_id=payload.get("assessment_id", "unknown"),
                            participant_id=payload.get("participant_id", "unknown"),
                            evaluation_id=payload.get("evaluation_id", "unknown"),
                        )
                        result = await service.generate_report(request)
                        logger.info("reporting_complete", report_id=result.report_id,
                                    total_score=result.report_content.total_score)
                    except Exception as exc:
                        logger.error("reporting_handler_error", error=str(exc), traceback=tb.format_exc())
                        raise

                await events.subscribe_and_process("assessorflow.reporting.trigger.sub", handle_trigger)
                logger.info("reporting_listening", topic="assessorflow.reporting.trigger")
        yield

    application = FastAPI(
        title="Reporting Agent (#9)",
        description="Per-participant feedback report generation (Phase 11)",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    application.state.reporting_service = service
    application.include_router(router)
    return application


app = create_app()
