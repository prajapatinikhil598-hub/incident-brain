"""Incident ingestion, triage, SSE streaming (Contract C), and HITL feedback endpoints."""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agent.orchestrator import get_orchestrator

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


class CreateIncidentRequest(BaseModel):
    external_key: str = "INC-19"
    service_name: str | None = None
    agent_mode: Literal["stateless", "hindsight"] = "hindsight"


class StartTriageRequest(BaseModel):
    agent_mode: Literal["stateless", "hindsight"] = "hindsight"
    bank_id: str | None = None


class FeedbackRequest(BaseModel):
    action_id: str | None = None
    approved: bool = True
    correction_note: str | None = None


@router.post("", status_code=201)
async def create_incident(req: CreateIncidentRequest) -> dict:
    orch = get_orchestrator()
    try:
        session = await orch.ingest_incident(
            external_key=req.external_key,
            service_name=req.service_name,
            agent_mode=req.agent_mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "incident_id": session.incident_id,
        "external_key": session.external_key,
        "service_name": session.service_name,
        "title": session.title,
        "status": session.status,
        "bank_id": session.bank_id,
        "platform_bank_id": session.platform_bank_id,
        "sanitized_logs": session.sanitized_logs,
        "recent_pr_diff": session.recent_pr_diff,
        "redactions": session.redactions,
    }


@router.post("/{incident_id}/triage", status_code=202)
async def start_triage(
    incident_id: str,
    req: StartTriageRequest,
    background_tasks: BackgroundTasks,
) -> dict:
    orch = get_orchestrator()
    if incident_id not in orch.sessions:
        raise HTTPException(status_code=404, detail="Incident not found")

    background_tasks.add_task(orch.run_triage, incident_id, req.agent_mode)
    return {
        "incident_id": incident_id,
        "status": "TRIAGING",
        "stream_url": f"/api/v1/incidents/{incident_id}/stream",
    }


@router.get("/{incident_id}/stream")
async def stream_incident(
    incident_id: str,
    last_event_id: int = Query(default=0),
) -> EventSourceResponse:
    orch = get_orchestrator()
    if incident_id not in orch.sessions:
        raise HTTPException(status_code=404, detail="Incident not found")

    queue: asyncio.Queue[dict] = asyncio.Queue()
    orch.subscribers.setdefault(incident_id, []).append(queue)

    async def event_generator() -> AsyncGenerator[dict, None]:
        try:
            # Replay missed events first
            for ev in orch.sessions[incident_id].events:
                if ev["step_index"] > last_event_id:
                    yield {
                        "id": str(ev["step_index"]),
                        "event": ev["event_type"],
                        "data": json.dumps(ev),
                    }
            while True:
                ev = await queue.get()
                yield {
                    "id": str(ev["step_index"]),
                    "event": ev["event_type"],
                    "data": json.dumps(ev),
                }
        finally:
            if incident_id in orch.subscribers and queue in orch.subscribers[incident_id]:
                orch.subscribers[incident_id].remove(queue)

    return EventSourceResponse(event_generator())


@router.post("/{incident_id}/feedback")
async def submit_feedback(incident_id: str, req: FeedbackRequest) -> dict:
    orch = get_orchestrator()
    if incident_id not in orch.sessions:
        raise HTTPException(status_code=404, detail="Incident not found")
    return await orch.submit_feedback(
        incident_id=incident_id,
        approved=req.approved,
        correction_note=req.correction_note,
    )
