"""Six-state deterministic IncidentBrain orchestrator with SSE streaming and Band AI / local mesh."""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.agent.band_client import BandDesktopBridge
from app.agent.groq_client import get_groq_gateway
from app.agent.memory_defense import scrub_telemetry
from app.agent.tools import classify_command
from app.data.fault_injector import load_demo_payload
from app.db.repo import (
    persist_incident_event,
    persist_incident_ingest,
    persist_incident_status_and_action,
)
from app.memory.hindsight_svc import get_hindsight_service
from app.memory.schemas import TriageDecisionSchema


logger = logging.getLogger(__name__)


@dataclass
class IncidentSession:
    """In-memory + DB-mirrored state for an active incident."""

    incident_id: str
    external_key: str
    service_name: str
    severity: str
    title: str
    raw_logs: str
    sanitized_logs: str
    xml_wrapped_logs: str
    recent_pr_diff: str | None
    bank_id: str
    platform_bank_id: str
    agent_mode: str = "hindsight"
    status: str = "INGESTED_AND_SCRUBBED"
    redactions: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None
    mttr_seconds: int | None = None
    human_corrections_count: int = 0
    started_at: float = field(default_factory=time.perf_counter)


class IncidentOrchestrator:
    """Coordinates the 6-state lifecycle, Band AI / fallback mesh, and Contract C SSE."""

    def __init__(self) -> None:
        self.hindsight = get_hindsight_service()
        self.groq = get_groq_gateway()
        self.band = BandDesktopBridge()
        self.sessions: dict[str, IncidentSession] = {}
        self.subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    def reset_demo(self) -> None:
        self.sessions.clear()
        self.subscribers.clear()
        self.hindsight.reset_to_baseline()

    async def _emit(self, incident_id: str, event_type: str, actor: str, payload: dict[str, Any], latency_ms: int = 0) -> None:
        session = self.sessions.get(incident_id)
        event = {
            "event_id": str(uuid.uuid4()),
            "incident_id": incident_id,
            "step_index": len(session.events) + 1 if session else 1,
            "actor": actor,
            "event_type": event_type,
            "payload": payload,
            "latency_ms": latency_ms,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if session:
            session.events.append(event)
        await persist_incident_event(
            incident_id=incident_id,
            step_index=event["step_index"],
            actor=actor,
            event_type=event_type,
            payload=payload,
            latency_ms=latency_ms,
        )
        for queue in self.subscribers.get(incident_id, []):
            await queue.put(event)

    async def ingest_incident(
        self,
        external_key: str,
        service_name: str | None = None,
        agent_mode: str = "hindsight",
        org_id: str | None = None,
    ) -> IncidentSession:
        """State 1: INGESTED_AND_SCRUBBED — run two-pass Memory Defense before any LLM/memory call."""
        payload = load_demo_payload(external_key)
        svc = service_name or payload["service_name"]
        svc_bank, platform_bank = self.hindsight.bank_ids_for(svc, org_id=org_id)
        resolved_org = org_id or self.hindsight.settings.default_org_id

        scrub = scrub_telemetry(payload["raw_logs"])
        redaction_dicts = [
            {
                "pattern_type": r.pattern_type,
                "placeholder": r.placeholder,
                "original_snippet_hash": r.original_snippet_hash,
                "action_taken": r.action_taken,
            }
            for r in scrub.redactions
        ]
        if redaction_dicts:
            self.hindsight.add_defense_logs(external_key, redaction_dicts)

        incident_id = str(uuid.uuid4())
        session = IncidentSession(
            incident_id=incident_id,
            external_key=external_key,
            service_name=svc,
            severity=payload["severity"],
            title=payload["title"],
            raw_logs=payload["raw_logs"],
            sanitized_logs=scrub.sanitized_text,
            xml_wrapped_logs=scrub.xml_wrapped_text,
            recent_pr_diff=payload.get("recent_pr_diff"),
            bank_id=svc_bank,
            platform_bank_id=platform_bank,
            agent_mode=agent_mode,
            status="INGESTED_AND_SCRUBBED",
            redactions=redaction_dicts,
        )
        self.sessions[incident_id] = session

        await persist_incident_ingest(
            incident_id=incident_id,
            external_key=external_key,
            bank_id=svc_bank,
            org_id=resolved_org,
            service_name=svc,
            severity=payload["severity"],
            title=payload["title"],
            symptom_summary=payload.get("symptom_summary", payload["title"]),
            raw_logs=payload["raw_logs"],
            sanitized_logs=scrub.sanitized_text,
            recent_pr_diff=payload.get("recent_pr_diff"),
            metrics_snapshot=payload.get("metrics_snapshot", {}),
            agent_mode=agent_mode,
            redactions=redaction_dicts,
        )

        await self._emit(
            incident_id,
            "security.redacted",
            "memory_defense",
            {
                "external_key": external_key,
                "redactions": redaction_dicts,
                "sanitized_logs": scrub.sanitized_text,
            },
        )
        return session

    async def run_triage(self, incident_id: str, agent_mode: str | None = None) -> None:
        """States 2–4: TRIAGING -> INVESTIGATING -> AWAITING_HITL."""
        session = self.sessions[incident_id]
        if agent_mode:
            session.agent_mode = agent_mode

        session.status = "TRIAGING"
        t0 = time.perf_counter()

        # Stateless mode: no Hindsight recall -> generic pod restart (session amnesia)
        if session.agent_mode == "stateless":
            await self._emit(
                incident_id,
                "agent.handoff",
                "@TriageScout",
                {
                    "mode": "stateless",
                    "message": f"No memory context. Proposing generic restart for {session.service_name} pods.",
                    "next_agent": "@RunbookCommander",
                },
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )
            decision = classify_command("restart_pod")
            action = {
                "action_id": str(uuid.uuid4()),
                "proposed_command": f"restart_pod {session.service_name}",
                "blast_radius": decision.blast_radius,
                "requires_hitl": decision.requires_hitl,
                "expected_outcome": "Transient 503s may clear after pod restart.",
                "root_cause": "Unknown transient pod instability (no PR/graph memory).",
            }
            session.pending_action = action
            session.status = "AWAITING_HITL"
            await self._emit(incident_id, "hitl.requested", "@RunbookCommander", action)
            return

        # Hindsight mode: 0ms Mental Model boot + TEMPR 4-channel recall
        mental_models = self.hindsight.read_mental_models(session.bank_id)
        tempr = await self.hindsight.recall_tempr_live(
            session.bank_id,
            f"{session.service_name} {session.sanitized_logs} {session.recent_pr_diff or ''}",
            max_tokens=2000,
        )

        has_redis_runbook = any(m.id == "mm-checkout-redis-runbook" for m in mental_models)
        next_agent = "@RunbookCommander" if has_redis_runbook else "@CodebaseForensics"
        band_info = await self.band.publish_handoff(
            incident_id=incident_id,
            actor="@TriageScout",
            next_agent=next_agent,
            summary=f"Loaded {len(mental_models)} Mental Models; TEMPR top={tempr.fused_top_k[:1]}",
        )
        await self._emit(
            incident_id,
            "agent.handoff",
            "@TriageScout",
            {
                "mode": "hindsight",
                "mental_models_loaded": [m.id for m in mental_models],
                "tempr_latency_ms": tempr.latency_ms,
                "tempr_top_k": tempr.fused_top_k[:2],
                "band_room": band_info["room"],
                "band_transport": band_info["transport"],
                "next_agent": next_agent,
            },
            latency_ms=tempr.latency_ms,
        )

        if not has_redis_runbook:
            session.status = "INVESTIGATING"
            await self.band.publish_handoff(
                incident_id=incident_id,
                actor="@CodebaseForensics",
                next_agent="@RunbookCommander",
                summary=session.recent_pr_diff or "No recent PR diff found",
            )
            await self._emit(
                incident_id,
                "agent.handoff",
                "@CodebaseForensics",
                {
                    "tool": "get_pr_diff",
                    "blast_radius": classify_command("get_pr_diff").blast_radius,
                    "finding": session.recent_pr_diff or "No recent PR diff found",
                    "next_agent": "@RunbookCommander",
                },
                latency_ms=120,
            )

        # 0ms Mental Model fast path when standing runbook already consolidated (INC-20 <2s SLA);
        # otherwise invoke live Groq cascade with deterministic offline guard fallback.
        proposed_cmd = "rollback_config"
        root_cause = (
            f"Shared Redis-Cluster-Prod pool exhaustion triggered by {session.recent_pr_diff}"
            if session.recent_pr_diff
            else "Redis-Cluster-Prod connection pool saturation"
        )
        expected_outcome = "Rolling back Redis pool cap to 500 and flushing stale keys restores 200 OK."
        model_used = "hindsight-mental-model (0ms)" if has_redis_runbook else "deterministic-offline-guard"

        if not has_redis_runbook:
            try:
                llm_out, model_used = await self.groq.generate_structured(
                    system_prompt=(
                        "You are @RunbookCommander in IncidentBrain. "
                        "Analyze the sanitized telemetry and Hindsight TEMPR context. "
                        "For proposed_command, choose one of: rollback_config, flush_stale_keys, check_redis_pool, get_pr_diff, read_service_logs."
                    ),
                    user_prompt=(
                        f"Incident: {session.external_key} ({session.service_name})\n"
                        f"Telemetry: {session.xml_wrapped_logs}\n"
                        f"PR Diff: {session.recent_pr_diff}\n"
                        f"Hindsight Top Recall: {tempr.fused_top_k[:2]}"
                    ),
                    schema=TriageDecisionSchema,
                )
                proposed_cmd = llm_out.proposed_command
                root_cause = llm_out.root_cause_hypothesis
                expected_outcome = llm_out.expected_outcome
            except Exception as exc:
                logger.warning(
                    "LLM triage cascade failed for %s; falling back to deterministic-offline-guard: %s",
                    session.external_key,
                    exc,
                )

        decision = classify_command(proposed_cmd)
        action = {
            "action_id": str(uuid.uuid4()),
            "proposed_command": f"{decision.command_name} ({session.recent_pr_diff or session.service_name})",
            "blast_radius": decision.blast_radius,
            "requires_hitl": decision.requires_hitl,
            "expected_outcome": expected_outcome,
            "root_cause": root_cause,
            "model_used": model_used,
            "tempr_trace": tempr.model_dump(),
        }
        session.pending_action = action
        session.status = "AWAITING_HITL"
        await persist_incident_status_and_action(incident_id=incident_id, status="AWAITING_HITL", action=action)
        await self._emit(incident_id, "hitl.requested", "@RunbookCommander", action)

    async def submit_feedback(
        self,
        incident_id: str,
        approved: bool,
        correction_note: str | None = None,
    ) -> dict[str, Any]:
        """States 5 & 6: EXECUTED_AND_VERIFIED -> CONSOLIDATING (300ms barrier)."""
        session = self.sessions[incident_id]
        if correction_note:
            session.human_corrections_count += 1

        if not approved and not correction_note:
            session.status = "FAILED_REMEDIATION"
            await persist_incident_status_and_action(incident_id=incident_id, status="FAILED_REMEDIATION")
            await self._emit(
                incident_id,
                "incident.verified",
                "engineer",
                {"verified": False, "status": "FAILED_REMEDIATION"},
            )
            return {"status": session.status, "consolidated": False}

        # State 5: Verify remediation outcome
        session.status = "EXECUTED_AND_VERIFIED"
        elapsed = max(1, int(time.perf_counter() - session.started_at))
        session.mttr_seconds = elapsed
        resolution = correction_note or (
            session.pending_action["expected_outcome"] if session.pending_action else "Verified rollback"
        )
        root_cause = (
            session.pending_action["root_cause"]
            if session.pending_action
            else (session.recent_pr_diff or session.title)
        )

        await self._emit(
            incident_id,
            "incident.verified",
            "engineer",
            {
                "verified": True,
                "mttr_seconds": elapsed,
                "human_corrections_count": session.human_corrections_count,
                "resolution": resolution,
            },
        )

        # State 6: Async consolidation + 300ms barrier
        session.status = "CONSOLIDATING"
        consolidation = await self.hindsight.retain_and_consolidate(
            service_name=session.service_name,
            incident_key=session.external_key,
            root_cause=root_cause,
            resolution=resolution,
            sanitized_logs=session.sanitized_logs,
        )
        await asyncio.sleep(0.3)
        session.status = "RESOLVED"
        await persist_incident_status_and_action(
            incident_id=incident_id,
            status="RESOLVED",
            mttr_seconds=elapsed,
            human_corrections_count=session.human_corrections_count,
            resolution_actual=resolution,
            root_cause_actual=root_cause,
        )

        await self._emit(
            incident_id,
            "memory.consolidated",
            "hindsight",
            {
                "external_key": session.external_key,
                "proof_count": consolidation["proof_count"],
                "mental_model": consolidation["mental_model"],
                "status": "RESOLVED",
            },
            latency_ms=300,
        )
        return {"status": session.status, "consolidated": True, **consolidation}


_orchestrator_singleton: IncidentOrchestrator | None = None


def get_orchestrator() -> IncidentOrchestrator:
    global _orchestrator_singleton
    if _orchestrator_singleton is None:
        _orchestrator_singleton = IncidentOrchestrator()
    return _orchestrator_singleton
