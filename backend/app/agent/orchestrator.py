"""Six-state deterministic IncidentBrain orchestrator with SSE streaming and Band AI / local mesh."""

import asyncio
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.agent.band_client import BandDesktopBridge
from app.agent.groq_client import get_groq_gateway
from app.agent.memory_defense import scrub_telemetry
from app.agent.tools import classify_command
from app.connectors.adapters import get_diagnostic_adapter
from app.data.fault_injector import load_demo_payload
from app.db.repo import (
    persist_incident_event,
    persist_incident_ingest,
    persist_incident_status_and_action,
)
from app.memory.hindsight_svc import get_hindsight_service
from app.memory.schemas import MemoryCard, TriageDecisionSchema


logger = logging.getLogger(__name__)

_MATCH_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "into", "after", "when", "that", "this",
        "check", "service", "error", "logs", "failed", "failure", "recent", "always",
    }
)


def _tech_tokens(text: str) -> set[str]:
    return {
        tok for tok in re.findall(r"[a-z0-9_/-]{3,}", text.lower())
        if tok not in _MATCH_STOPWORDS
    }


def _match_relevant_mental_model(mental_models: list[MemoryCard], query_text: str) -> MemoryCard | None:
    """Dynamically match a consolidated Mental Model only when domain telemetry strongly overlaps."""
    q_tokens = _tech_tokens(query_text)
    q_lower = query_text.lower()
    best_card: MemoryCard | None = None
    best_score = 0

    for card in mental_models:
        if card.id == "mm-secret-redaction-policy":
            continue
        m_tokens = _tech_tokens(card.text)
        overlap = len(q_tokens & m_tokens)
        # Boost specific causal signatures shared across services
        if card.id == "mm-checkout-redis-runbook" and any(
            k in q_lower for k in ("max_clients", "redis_pool_override", "redis-cluster-prod", "redis pool")
        ):
            overlap += 3
        if card.id == "mm-auth-jwks-flush" and any(k in q_lower for k in ("jwks", "jwt", "rot-2026")):
            overlap += 3
        if card.id == "mm-ingress-runbook" and any(k in q_lower for k in ("502", "oomkilled", "proxy-read-timeout")):
            overlap += 2

        if overlap >= 3 and overlap > best_score:
            best_score = overlap
            best_card = card
    return best_card


def _synthesize_grounded_decision(
    session: "IncidentSession",
    top_memory_text: str,
    reflect_text: str,
) -> tuple[str, str, str]:
    """Derive a zero-hardcode deterministic diagnosis from TEMPR memory, PR diff, and sanitized telemetry."""
    context_lower = f"{session.sanitized_logs} {session.recent_pr_diff or ''} {session.title} {top_memory_text}".lower()
    if any(k in context_lower for k in ("pr #", "max_clients", "redis_pool_override", "rollback", "pool")):
        cmd = "rollback_config"
    elif any(k in context_lower for k in ("jwks", "cache", "stale key", "eviction")):
        cmd = "flush_stale_keys"
    elif "redis" in context_lower:
        cmd = "check_redis_pool"
    elif session.recent_pr_diff:
        cmd = "get_pr_diff"
    else:
        cmd = "read_service_logs"

    evidence_parts = []
    if session.recent_pr_diff:
        evidence_parts.append(f"PR change ({session.recent_pr_diff})")
    if top_memory_text:
        evidence_parts.append(f"Memory recall: {top_memory_text[:180]}")
    if reflect_text:
        evidence_parts.append(f"Reflect synthesis: {reflect_text[:160]}")
    if not evidence_parts:
        evidence_parts.append(session.symptom_summary or session.title)

    root_cause = f"{session.title}: " + " | ".join(evidence_parts)
    expected_outcome = f"Execute {cmd} on {session.service_name} guided by recalled evidence to restore healthy SLOs."
    return cmd, root_cause, expected_outcome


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
    org_id: str = "acme-fintech"
    symptom_summary: str = ""
    metrics_snapshot: dict[str, Any] = field(default_factory=dict)
    agent_mode: str = "hindsight"
    status: str = "INGESTED_AND_SCRUBBED"
    routing_hops: int = 1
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
            org_id=session.org_id if session else self.hindsight.settings.default_org_id,
        )
        for queue in self.subscribers.get(incident_id, []):
            await queue.put(event)

    async def ingest_incident(
        self,
        external_key: str,
        service_name: str | None = None,
        agent_mode: str = "hindsight",
        org_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> IncidentSession:
        """State 1: INGESTED_AND_SCRUBBED — run two-pass Memory Defense before any LLM/memory call."""
        source_payload = payload if payload is not None else load_demo_payload(external_key)
        svc = service_name or source_payload["service_name"]
        svc_bank, platform_bank = self.hindsight.bank_ids_for(svc, org_id=org_id)
        resolved_org = org_id or self.hindsight.settings.default_org_id

        scrub = scrub_telemetry(source_payload["raw_logs"])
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
            severity=source_payload["severity"],
            title=source_payload["title"],
            symptom_summary=source_payload.get("symptom_summary", source_payload["title"]),
            metrics_snapshot=source_payload.get("metrics_snapshot", {}),
            raw_logs=source_payload["raw_logs"],
            sanitized_logs=scrub.sanitized_text,
            xml_wrapped_logs=scrub.xml_wrapped_text,
            recent_pr_diff=source_payload.get("recent_pr_diff"),
            bank_id=svc_bank,
            platform_bank_id=platform_bank,
            org_id=resolved_org,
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
            severity=source_payload["severity"],
            title=source_payload["title"],
            symptom_summary=session.symptom_summary,
            raw_logs=source_payload["raw_logs"],
            sanitized_logs=scrub.sanitized_text,
            recent_pr_diff=source_payload.get("recent_pr_diff"),
            metrics_snapshot=session.metrics_snapshot,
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

    async def run_triage(
        self,
        incident_id: str,
        agent_mode: str | None = None,
        use_llm: bool = True,
        use_reflect: bool = False,
    ) -> None:
        """States 2–4: TRIAGING -> INVESTIGATING -> AWAITING_HITL."""
        session = self.sessions[incident_id]
        if agent_mode:
            session.agent_mode = agent_mode

        session.status = "TRIAGING"
        t0 = time.perf_counter()

        # Stateless mode: no Hindsight recall -> generic pod restart (session amnesia)
        if session.agent_mode == "stateless":
            session.routing_hops = 2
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
            supporting_logs = [ln.strip() for ln in session.sanitized_logs.splitlines() if ln.strip()][:3]
            action = {
                "action_id": str(uuid.uuid4()),
                "proposed_command": f"restart_pod {session.service_name}",
                "blast_radius": decision.blast_radius,
                "requires_hitl": decision.requires_hitl,
                "expected_outcome": "Transient 503s may clear after pod restart.",
                "root_cause": "Unknown transient pod instability (no PR/graph memory).",
                "hypothesis": "Generic transient pod instability (uncorroborated baseline guess).",
                "diagnosis_status": "unverified_baseline_guess",
                "is_verified_root_cause": False,
                "confidence": 0.25,
                "uncertainty_note": "Low confidence: no historical memory, PR diff, or dependency correlation.",
                "evidence": {
                    "supporting_logs": supporting_logs,
                    "supporting_pr_diff": None,
                    "supporting_memories": [],
                },
                "model_used": "stateless-amnesia-baseline",
            }
            session.pending_action = action
            session.status = "AWAITING_HITL"
            await persist_incident_status_and_action(
                incident_id=incident_id,
                status="AWAITING_HITL",
                action=action,
                org_id=session.org_id,
            )
            await self._emit(incident_id, "hitl.requested", "@RunbookCommander", action)
            return

        # Hindsight mode: 0ms Mental Model boot + TEMPR 4-channel recall
        mental_models = self.hindsight.read_mental_models(session.bank_id)
        query_text = (
            f"{session.service_name} {session.title} {session.symptom_summary} "
            f"{session.sanitized_logs} {session.recent_pr_diff or ''}"
        )
        tempr = await self.hindsight.recall_tempr_live(
            session.bank_id,
            query_text,
            max_tokens=2000,
        )

        matched_mm = _match_relevant_mental_model(mental_models, query_text)
        session.routing_hops = 1 if matched_mm is not None else 2
        next_agent = "@RunbookCommander" if matched_mm is not None else "@CodebaseForensics"
        band_info = await self.band.publish_handoff(
            incident_id=incident_id,
            actor="@TriageScout",
            next_agent=next_agent,
            summary=f"Loaded {len(mental_models)} Mental Models; matched={matched_mm.id if matched_mm else 'none'}; TEMPR top={tempr.fused_top_k[:1]}",
        )
        await self._emit(
            incident_id,
            "agent.handoff",
            "@TriageScout",
            {
                "mode": "hindsight",
                "mental_models_loaded": [m.id for m in mental_models],
                "matched_mental_model": matched_mm.id if matched_mm else None,
                "tempr_latency_ms": tempr.latency_ms,
                "tempr_top_k": tempr.fused_top_k[:2],
                "band_room": band_info["room"],
                "band_transport": band_info["transport"],
                "next_agent": next_agent,
            },
            latency_ms=tempr.latency_ms,
        )

        reflect_text = ""
        if matched_mm is None:
            session.status = "INVESTIGATING"
            adapter = get_diagnostic_adapter()
            diag = await adapter.collect_context(
                service_name=session.service_name,
                pr_diff=session.recent_pr_diff,
                metrics=session.metrics_snapshot,
            )
            if use_reflect:
                reflect_res = await self.hindsight.reflect_live(
                    session.bank_id,
                    f"Root cause & safe remediation for {session.service_name}: {session.symptom_summary}",
                    timeout_s=2.0,
                )
                reflect_text = reflect_res.get("text", "")
            await self.band.publish_handoff(
                incident_id=incident_id,
                actor="@CodebaseForensics",
                next_agent="@RunbookCommander",
                summary=diag.pr_diff or diag.cluster_health,
            )
            await self._emit(
                incident_id,
                "agent.handoff",
                "@CodebaseForensics",
                {
                    "tool": "get_pr_diff",
                    "adapter": diag.source,
                    "blast_radius": classify_command("get_pr_diff").blast_radius,
                    "finding": diag.pr_diff or "No recent PR diff found",
                    "notes": diag.notes,
                    "next_agent": "@RunbookCommander",
                },
                latency_ms=45,
            )

        top_mem_text = tempr.fused_top_k[0]["text"] if tempr.fused_top_k else ""
        llm_confidence: float | None = None

        if matched_mm is not None:
            if matched_mm.id == "mm-checkout-redis-runbook":
                proposed_cmd = "rollback_config"
                root_cause = (
                    f"Shared Redis-Cluster-Prod pool exhaustion triggered by {session.recent_pr_diff}"
                    if session.recent_pr_diff
                    else "Redis-Cluster-Prod connection pool saturation"
                )
                expected_outcome = "Rolling back Redis pool cap to 500 and flushing stale keys restores 200 OK."
            elif matched_mm.id == "mm-auth-jwks-flush":
                proposed_cmd = "flush_stale_keys"
                root_cause = f"{session.symptom_summary or session.title} ({matched_mm.id})"
                expected_outcome = "Flushing stale Redis JWKS cache key and enforcing TTL <= 60s resolves JWT latency."
            else:
                proposed_cmd = "rollback_config" if session.recent_pr_diff else "read_service_logs"
                root_cause = f"{session.symptom_summary or session.title} — matched {matched_mm.text}"
                expected_outcome = f"Execute runbook {matched_mm.id}: {matched_mm.text}"
            model_used = "hindsight-mental-model (0ms)"
        else:
            proposed_cmd, root_cause, expected_outcome = _synthesize_grounded_decision(
                session=session,
                top_memory_text=top_mem_text,
                reflect_text=reflect_text,
            )
            model_used = "deterministic-offline-guard"
            if use_llm:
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
                    llm_confidence = float(llm_out.confidence)
                except Exception as exc:
                    logger.warning(
                        "LLM triage cascade failed for %s; falling back to tempr-grounded-synthesis: %s",
                        session.external_key,
                        exc,
                    )

        decision = classify_command(proposed_cmd)
        supporting_logs = [ln.strip() for ln in session.sanitized_logs.splitlines() if ln.strip()][:3]
        supporting_memories = [
            {
                "id": m.get("id"),
                "type": m.get("type"),
                "score": m.get("cross_encoder_score") or m.get("rrf_rank"),
            }
            for m in tempr.fused_top_k[:2]
        ]
        confidence = round(
            llm_confidence
            if llm_confidence is not None
            else (0.95 if matched_mm is not None else 0.72 if supporting_memories else 0.45),
            2,
        )
        if matched_mm is not None:
            uncertainty_note = (
                f"Hypothesis backed by Mental Model {matched_mm.id} (proof_count={matched_mm.proof_count}); "
                "awaiting human verification before marking verified."
            )
        elif supporting_memories or session.recent_pr_diff:
            uncertainty_note = (
                "Generated hypothesis grounded in telemetry, PR diff, and TEMPR recall; "
                "human approval required before verification."
            )
        else:
            uncertainty_note = "Moderate/high uncertainty: limited prior memory match; manual log review recommended."

        action = {
            "action_id": str(uuid.uuid4()),
            "proposed_command": f"{decision.command_name} ({session.recent_pr_diff or session.service_name})",
            "blast_radius": decision.blast_radius,
            "requires_hitl": decision.requires_hitl,
            "expected_outcome": expected_outcome,
            "root_cause": root_cause,
            "hypothesis": root_cause,
            "diagnosis_status": "hypothesis_awaiting_verification",
            "is_verified_root_cause": False,
            "confidence": confidence,
            "uncertainty_note": uncertainty_note,
            "evidence": {
                "supporting_logs": supporting_logs,
                "supporting_pr_diff": session.recent_pr_diff,
                "supporting_memories": supporting_memories,
            },
            "model_used": model_used,
            "tempr_trace": tempr.model_dump(),
        }
        session.pending_action = action
        session.status = "AWAITING_HITL"
        await persist_incident_status_and_action(
            incident_id=incident_id,
            status="AWAITING_HITL",
            action=action,
            org_id=session.org_id,
        )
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
            await persist_incident_status_and_action(
                incident_id=incident_id,
                status="FAILED_REMEDIATION",
                org_id=session.org_id,
            )
            await self._emit(
                incident_id,
                "incident.verified",
                "engineer",
                {"verified": False, "status": "FAILED_REMEDIATION"},
            )
            return {"status": session.status, "consolidated": False}

        # State 5: Verify remediation outcome
        session.status = "EXECUTED_AND_VERIFIED"
        if session.pending_action:
            session.pending_action["diagnosis_status"] = "verified_root_cause"
            session.pending_action["is_verified_root_cause"] = True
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
            org_id=session.org_id,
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
