"""Best-effort async PostgreSQL Layer 2 persistence helpers for live incidents, events, and audits."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, text

from app.db.models import Incident, IncidentEvent, MemoryBank, MemoryDefenseLog, RemediationAction
from app.db.session import AsyncSessionLocal

LIVE_DEMO_KEYS = ("INC-19", "INC-20", "INC-ADV-01")


async def set_org_context(session: Any, org_id: str) -> None:
    """Enforce native PostgreSQL RLS for the current transaction via non-superuser role."""
    await session.execute(text("SET LOCAL ROLE incidentbrain_app"))
    await session.execute(text("SELECT set_config('app.current_org_id', :org_id, true)"), {"org_id": org_id})


async def _ensure_bank(session: Any, bank_id: str, org_id: str, display_name: str) -> None:
    existing = await session.get(MemoryBank, bank_id)
    if existing is None:
        session.add(MemoryBank(bank_id=bank_id, tenant_id=org_id, display_name=display_name))
        await session.flush()


async def persist_incident_ingest(
    incident_id: str,
    external_key: str,
    bank_id: str,
    org_id: str,
    service_name: str,
    severity: str,
    title: str,
    symptom_summary: str,
    raw_logs: str,
    sanitized_logs: str,
    recent_pr_diff: str | None,
    metrics_snapshot: dict[str, Any],
    agent_mode: str,
    redactions: list[dict[str, Any]],
) -> None:
    async def _run() -> None:
        uid = uuid.UUID(incident_id)
        async with AsyncSessionLocal() as db:
            await set_org_context(db, org_id)
            await _ensure_bank(db, bank_id, org_id, service_name)
            await db.execute(delete(Incident).where(Incident.external_key == external_key))
            db.add(
                Incident(
                    incident_id=uid,
                    external_key=external_key,
                    bank_id=bank_id,
                    service_name=service_name,
                    severity=severity,
                    title=title,
                    symptom_summary=symptom_summary,
                    raw_logs=raw_logs,
                    sanitized_logs=sanitized_logs,
                    recent_pr_diff=recent_pr_diff,
                    metrics_snapshot=metrics_snapshot,
                    status="INGESTED_AND_SCRUBBED",
                    agent_mode=agent_mode,
                )
            )
            for item in redactions:
                db.add(
                    MemoryDefenseLog(
                        bank_id=bank_id,
                        incident_id=uid,
                        pattern_matched=item["pattern_type"],
                        redacted_placeholder=item["placeholder"],
                        original_snippet_hash=item["original_snippet_hash"][:64],
                        action_taken=item.get("action_taken", "redacted"),
                    )
                )
            await db.commit()

    try:
        await asyncio.wait_for(_run(), timeout=1.5)
    except Exception:
        pass


async def persist_incident_event(
    incident_id: str,
    step_index: int,
    actor: str,
    event_type: str,
    payload: dict[str, Any],
    latency_ms: int = 0,
    org_id: str = "acme-fintech",
) -> None:
    async def _run() -> None:
        uid = uuid.UUID(incident_id)
        async with AsyncSessionLocal() as db:
            await set_org_context(db, org_id)
            db.add(
                IncidentEvent(
                    incident_id=uid,
                    step_index=step_index,
                    actor=actor,
                    event_type=event_type,
                    payload=payload,
                    latency_ms=latency_ms,
                )
            )
            await db.commit()

    try:
        await asyncio.wait_for(_run(), timeout=1.0)
    except Exception:
        pass


async def persist_incident_status_and_action(
    incident_id: str,
    status: str,
    action: dict[str, Any] | None = None,
    mttr_seconds: int | None = None,
    human_corrections_count: int | None = None,
    resolution_actual: str | None = None,
    root_cause_actual: str | None = None,
    org_id: str = "acme-fintech",
) -> None:
    async def _run() -> None:
        uid = uuid.UUID(incident_id)
        async with AsyncSessionLocal() as db:
            await set_org_context(db, org_id)
            inc = await db.get(Incident, uid)
            if inc is not None:
                inc.status = status
                if mttr_seconds is not None:
                    inc.mttr_seconds = mttr_seconds
                if human_corrections_count is not None:
                    inc.human_corrections_count = human_corrections_count
                if resolution_actual is not None:
                    inc.resolution_actual = resolution_actual
                if root_cause_actual is not None:
                    inc.root_cause_actual = root_cause_actual
                if status == "RESOLVED":
                    inc.resolved_at = datetime.now(timezone.utc)
            if action is not None:
                db.add(
                    RemediationAction(
                        action_id=uuid.UUID(action["action_id"]),
                        incident_id=uid,
                        proposed_command=action["proposed_command"],
                        blast_radius=action["blast_radius"],
                        requires_hitl=action["requires_hitl"],
                        execution_status="pending" if action["requires_hitl"] else "auto_approved",
                        expected_outcome=action.get("expected_outcome"),
                    )
                )
            await db.commit()

    try:
        await asyncio.wait_for(_run(), timeout=1.0)
    except Exception:
        pass


async def reset_live_demo_db(org_id: str = "acme-fintech") -> None:
    async def _run() -> None:
        async with AsyncSessionLocal() as db:
            await set_org_context(db, org_id)
            await db.execute(delete(Incident).where(Incident.external_key.in_(LIVE_DEMO_KEYS)))
            await db.execute(
                text(
                    "DELETE FROM memory_defense_logs WHERE incident_id IS NULL "
                    "AND original_snippet_hash NOT IN (SELECT original_snippet_hash FROM memory_defense_logs LIMIT 2)"
                )
            )
            await db.commit()

    try:
        await asyncio.wait_for(_run(), timeout=1.5)
    except Exception:
        pass
