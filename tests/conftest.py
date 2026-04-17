"""Shared test fixtures."""
import pytest

from reporting_agent.adapters.assessment_stub import StubAssessmentAdapter
from reporting_agent.adapters.event_stub import StubEventAdapter
from reporting_agent.adapters.llm_stub import StubLlmAdapter
from reporting_agent.domain.report_generator import ReportGenerator
from reporting_agent.domain.topic_gap_analyzer import TopicGapAnalyzer
from reporting_agent.domain.service import ReportingService


@pytest.fixture
def llm():
    return StubLlmAdapter()


@pytest.fixture
def assessment():
    return StubAssessmentAdapter()


@pytest.fixture
def events():
    return StubEventAdapter()


@pytest.fixture
def report_generator(llm):
    return ReportGenerator(llm=llm)


@pytest.fixture
def topic_gap_analyzer(llm):
    return TopicGapAnalyzer(llm=llm)


@pytest.fixture
def service(assessment, report_generator, topic_gap_analyzer, events):
    return ReportingService(
        assessment=assessment,
        report_generator=report_generator,
        topic_gap_analyzer=topic_gap_analyzer,
        events=events,
    )
