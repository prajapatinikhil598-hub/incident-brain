"""Production Live Webhook & Realistic Loghub Replay Endpoints (v3 Sec 6.3)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.agent.orchestrator import get_orchestrator
from app.api.deps import resolve_org_id
from app.connectors.adapters import LiveConnectorAdapter
from app.data.realistic_replay import available_realistic_sources, build_loghub_replay_payload

router = APIRouter(prefix="/api/v1", tags=["webhooks"])


class PagerDutyWebhookRequest(BaseModel):
    incident_key: str | None = None
    service: str = "checkout-api"
    severity: str = "SEV-1"
    title: str
    raw_logs: str
    pr_diff: str | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)


class AlertmanagerAlert(BaseModel):
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    status: str = "firing"


class AlertmanagerWebhookRequest(BaseModel):
    alerts: list[AlertmanagerAlert]
    receiver: str = "incidentbrain-webhook"


class GitHubPRWebhookRequest(BaseModel):
    repository: str
    pr_number: int
    title: str
    diff_summary: str
    service: str = "checkout-api"
    logs: str = ""


class LoghubReplayRequest(BaseModel):
    dataset: str = "bgl"
    line_offset: int = 0
    window: int = 6
    agent_mode: str = "hindsight"


async def _ingest_and_enqueue(
    payload: dict[str, Any],
    agent_mode: str,
    org_id: str,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    orch = get_orchestrator()
    session = await orch.ingest_incident(
        external_key=payload["external_key"],
        service_name=payload["service_name"],
        agent_mode=agent_mode,
        org_id=org_id,
        payload=payload,
    )
    background_tasks.add_task(orch.run_triage, session.incident_id, agent_mode)
    return {
        "incident_id": session.incident_id,
        "external_key": session.external_key,
        "service_name": session.service_name,
        "status": session.status,
        "redactions_count": len(session.redactions),
        "bank_id": session.bank_id,
        "sse_url": f"/api/v1/incidents/{session.incident_id}/stream",
    }


@router.get("/connectors/status")
async def get_connectors_status() -> dict[str, Any]:
    adapter = LiveConnectorAdapter()
    return {
        "connector": adapter.status_snapshot(),
        "realistic_data_sources": available_realistic_sources(),
    }


@router.post("/webhooks/pagerduty")
async def ingest_pagerduty_webhook(
    req: PagerDutyWebhookRequest,
    background_tasks: BackgroundTasks,
    org_id: str = Depends(resolve_org_id),
) -> dict[str, Any]:
    ext_key = req.incident_key or f"PD-{uuid.uuid4().hex[:6].upper()}"
    payload = {
        "external_key": ext_key,
        "service_name": req.service,
        "severity": req.severity,
        "title": req.title,
        "symptom_summary": req.title,
        "raw_logs": req.raw_logs,
        "recent_pr_diff": req.pr_diff,
        "metrics_snapshot": req.metrics,
    }
    return await _ingest_and_enqueue(payload, "hindsight", org_id, background_tasks)


@router.post("/webhooks/alertmanager")
async def ingest_alertmanager_webhook(
    req: AlertmanagerWebhookRequest,
    background_tasks: BackgroundTasks,
    org_id: str = Depends(resolve_org_id),
) -> dict[str, Any]:
    if not req.alerts:
        raise HTTPException(status_code=400, detail="Alertmanager payload must include at least one alert")
    first = req.alerts[0]
    service = first.labels.get("service", first.labels.get("job", "checkout-api"))
    alertname = first.labels.get("alertname", "PrometheusAlert")
    sev = first.labels.get("severity", "SEV-1").upper()
    summary = first.annotations.get("summary") or first.annotations.get("description") or alertname
    raw_logs = "\n".join(
        f"[{a.status.upper()}] alert={a.labels.get('alertname', 'alert')} service={a.labels.get('service', service)} "
        f"detail={a.annotations.get('description', a.annotations.get('summary', 'firing'))}"
        for a in req.alerts
    )
    ext_key = f"AM-{uuid.uuid4().hex[:6].upper()}"
    payload = {
        "external_key": ext_key,
        "service_name": service,
        "severity": sev,
        "title": f"{alertname}: {summary[:120]}",
        "symptom_summary": summary,
        "raw_logs": raw_logs,
        "recent_pr_diff": first.annotations.get("recent_pr_diff"),
        "metrics_snapshot": {"receiver": req.receiver, "alerts_count": len(req.alerts)},
    }
    return await _ingest_and_enqueue(payload, "hindsight", org_id, background_tasks)


@router.post("/webhooks/github")
async def ingest_github_pr_webhook(
    req: GitHubPRWebhookRequest,
    background_tasks: BackgroundTasks,
    org_id: str = Depends(resolve_org_id),
) -> dict[str, Any]:
    ext_key = f"GH-PR{req.pr_number}-{uuid.uuid4().hex[:4].upper()}"
    raw_logs = req.logs or (
        f"[GITHUB PR #{req.pr_number}] repo={req.repository} title={req.title}\n"
        f"diff: {req.diff_summary}"
    )
    payload = {
        "external_key": ext_key,
        "service_name": req.service,
        "severity": "SEV-2",
        "title": f"GitHub PR #{req.pr_number} regression watch: {req.title}",
        "symptom_summary": req.diff_summary[:200],
        "raw_logs": raw_logs,
        "recent_pr_diff": f"PR #{req.pr_number}: {req.diff_summary}",
        "metrics_snapshot": {"repository": req.repository, "pr_number": req.pr_number},
    }
    return await _ingest_and_enqueue(payload, "hindsight", org_id, background_tasks)


@router.post("/incidents/replay-loghub")
async def replay_loghub_incident(
    req: LoghubReplayRequest,
    background_tasks: BackgroundTasks,
    org_id: str = Depends(resolve_org_id),
) -> dict[str, Any]:
    try:
        payload = build_loghub_replay_payload(
            dataset=req.dataset,
            line_offset=req.line_offset,
            window=req.window,
        )
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await _ingest_and_enqueue(payload, req.agent_mode, org_id, background_tasks)
