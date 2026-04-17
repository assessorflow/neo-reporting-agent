"""Tests for API endpoints."""
import pytest
from httpx import ASGITransport, AsyncClient
from reporting_agent.main import create_app


@pytest.fixture
def app():
    return create_app()


@pytest.mark.asyncio
class TestApi:

    async def test_health(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/health")
        assert resp.status_code == 200
        assert resp.json()["service"] == "reporting-agent"

    async def test_report_200(self, app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.post("/report", json={
                "workflow_id": "wf-api",
                "assessment_id": "test",
                "participant_id": "p-001",
                "evaluation_id": "eval-001",
            })
        assert resp.status_code == 200
        body = resp.json()
        assert body["report_id"]
        assert body["report_content"]["total_score"] == 8.0
        assert len(body["report_content"]["per_question_feedback"]) == 3
