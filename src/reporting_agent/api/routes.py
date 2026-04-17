"""API routes — POST /report, GET /health."""
from __future__ import annotations

from fastapi import APIRouter, Request

from reporting_agent.api.schemas import ReportRequest

router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "healthy", "service": "reporting-agent"}


@router.post("/report")
async def generate_report(request: Request, body: ReportRequest):
    service = request.app.state.reporting_service
    return await service.generate_report(body)
