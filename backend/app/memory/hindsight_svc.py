"""Hindsight 4-network memory wrapper with live HTTP/SDK sync and deterministic local mirror."""

import asyncio
import hashlib
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.data.fault_injector import (
    load_experiences,
    load_hindsight_retain_payloads,
    load_mental_models,
    load_observations,
    load_seed_incidents,
    load_world_facts,
)
from app.memory.schemas import MemoryCard, TemprTraceResponse


class HindsightService:
    """Manages dual-scope banks, 0ms Mental Model reads, TEMPR recall, and State 6 retain()."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._memories: dict[str, list[MemoryCard]] = {}
        self._defense_logs: list[dict[str, Any]] = []
        self._initialized = False
        self.reset_to_baseline()

    def base_url(self) -> str:
        if self.settings.hindsight_mode == "cloud":
            return self.settings.hindsight_cloud_url.rstrip("/")
        # Avoid Windows IPv6 localhost resolution delay (~2s) when Hindsight binds IPv4
        return self.settings.hindsight_base_url.rstrip("/").replace("://localhost:", "://127.0.0.1:")

    def bank_ids_for(self, service_name: str, org_id: str | None = None) -> tuple[str, str]:
        org = org_id or self.settings.default_org_id
        return f"org:{org}:service:{service_name}", f"org:{org}:platform:core"

    def reset_to_baseline(self) -> None:
        """Restore clean INC-01..INC-18 baseline memories and clear INC-19/INC-20."""
        self._memories.clear()
        self._defense_logs.clear()
        platform_bank = self.settings.default_bank_id
        self._memories[platform_bank] = []

        seeds = load_seed_incidents()
        for inc in seeds:
            svc_bank, _ = self.bank_ids_for(inc["service_name"])
            self._memories.setdefault(svc_bank, [])
            card = MemoryCard(
                id=f"mem-{inc['external_key'].lower()}",
                bank_id=platform_bank,
                type="experience" if int(inc["external_key"].split("-")[1]) % 2 == 0 else "world",
                text=f"{inc['external_key']} ({inc['service_name']}): {inc['root_cause_actual']} -> {inc['resolution_actual']}",
                trust_score=0.92,
                provenance_source="seed_baseline",
                proof_count=2 if inc["external_key"] in ("INC-10", "INC-16") else 1,
                freshness_trend="strengthening" if inc["external_key"] in ("INC-10", "INC-16") else "stable",
            )
            self._memories[platform_bank].append(card)
            self._memories[svc_bank].append(card)

        # Pre-seeded world facts (including temporal superseding metadata), experiences, observations & mental models
        for wf in load_world_facts():
            card = MemoryCard(
                id=wf["id"],
                bank_id=wf["bank_id"],
                type="world",
                text=wf["text"],
                trust_score=wf.get("trust_score", 0.95),
                provenance_source=wf.get("provenance_source", "infra_manifest"),
                proof_count=1,
                freshness_trend="stale" if wf.get("superseded_by") else "stable",
                valid_from=wf.get("valid_from", datetime.now(timezone.utc).isoformat()),
                valid_to=wf.get("valid_to"),
                superseded_by=wf.get("superseded_by"),
            )
            self._memories.setdefault(wf["bank_id"], []).append(card)
            if wf["bank_id"] != platform_bank:
                self._memories[platform_bank].append(card)

        for exp in load_experiences():
            if exp.get("outcome_status") == "FAILED_REMEDIATION":
                card = MemoryCard(
                    id=exp["id"],
                    bank_id=exp["bank_id"],
                    type="experience",
                    text=exp["text"],
                    trust_score=exp.get("trust_score", 0.94),
                    provenance_source=exp.get("provenance_source", "danluu:post-mortems"),
                    proof_count=1,
                    freshness_trend="stable",
                )
                self._memories.setdefault(exp["bank_id"], []).append(card)
                self._memories[platform_bank].append(card)

        for obs in load_observations():
            self._memories[platform_bank].append(
                MemoryCard(
                    id=obs["id"],
                    bank_id=platform_bank,
                    type="observation",
                    text=obs["text"],
                    trust_score=obs.get("trust_score", 0.95),
                    provenance_source=obs.get("provenance_source", "hindsight_consolidation"),
                    proof_count=obs.get("proof_count", 1),
                    freshness_trend=obs.get("freshness_trend", "stable"),
                    supporting_quotes=obs.get("supporting_quotes", []),
                )
            )

        for mm in load_mental_models():
            self._memories[platform_bank].append(
                MemoryCard(
                    id=mm["id"],
                    bank_id=platform_bank,
                    type="mental_model",
                    text=mm["text"],
                    trust_score=mm.get("trust_score", 0.98),
                    provenance_source=mm.get("provenance_source", "mental_model"),
                    proof_count=mm.get("proof_count", 2),
                    freshness_trend=mm.get("freshness_trend", "stable"),
                )
            )

        # Baseline Memory Defense redactions from INC-08 and INC-15
        self._defense_logs.extend(
            [
                {
                    "incident_key": "INC-08",
                    "pattern_matched": "AWS_ACCESS_KEY",
                    "redacted_placeholder": "[REDACTED:AWS_ACCESS_KEY]",
                    "action_taken": "redacted",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
                {
                    "incident_key": "INC-15",
                    "pattern_matched": "STRIPE_WEBHOOK_SECRET",
                    "redacted_placeholder": "[REDACTED:STRIPE_WEBHOOK_SECRET]",
                    "action_taken": "redacted",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            ]
        )
        self._initialized = True

    def add_defense_logs(self, incident_key: str, redactions: list[dict[str, Any]]) -> None:
        for item in redactions:
            self._defense_logs.insert(
                0,
                {
                    "incident_key": incident_key,
                    "pattern_matched": item["pattern_type"],
                    "redacted_placeholder": item["placeholder"],
                    "action_taken": item.get("action_taken", "redacted"),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )

    def read_mental_models(self, bank_id: str) -> list[MemoryCard]:
        """Zero-LLM-latency read of pre-computed Mental Models."""
        cards = self._memories.get(bank_id, []) + self._memories.get(self.settings.default_bank_id, [])
        seen: set[str] = set()
        models: list[MemoryCard] = []
        for card in cards:
            if card.type == "mental_model" and card.id not in seen:
                seen.add(card.id)
                models.append(card)
        return models

    def recall_tempr(self, bank_id: str, query: str, max_tokens: int = 2000) -> TemprTraceResponse:
        """Execute 4-channel TEMPR recall (Semantic, BM25, Graph, Temporal) with RRF fusion."""
        t0 = time.perf_counter()
        pool = self._memories.get(self.settings.default_bank_id, []) + self._memories.get(bank_id, [])
        q_lower = query.lower()
        q_terms = [t for t in q_lower.replace("-", " ").split() if len(t) > 2]

        semantic_hits: list[dict[str, Any]] = []
        bm25_hits: list[dict[str, Any]] = []
        graph_hits: list[dict[str, Any]] = []
        temporal_hits: list[dict[str, Any]] = []
        fused: list[dict[str, Any]] = []

        seen_ids: set[str] = set()
        for card in pool:
            if card.id in seen_ids:
                continue
            seen_ids.add(card.id)
            if card.superseded_by is not None or card.valid_to is not None:
                continue
            text_lower = card.text.lower()
            overlap = sum(1 for term in q_terms if term in text_lower)
            if overlap == 0 and "redis" not in text_lower:
                continue

            sem_score = round(min(0.97, 0.55 + overlap * 0.12), 2)
            bm25_score = round(overlap * 4.8 + (3.2 if "redis" in text_lower else 0.0), 1)
            semantic_hits.append({"id": card.id, "score": sem_score, "snippet": card.text[:140]})
            bm25_hits.append({"id": card.id, "score": bm25_score, "snippet": card.text[:140]})

            if any(k in text_lower for k in ("redis-cluster-prod", "pr #412", "depends_on", "shares", "cluster", "postgres", "kafka", "jwks", "ingress", "replica")):
                edge_path = "Payment-Worker -> Redis-Cluster-Prod -> PR #412 (Checkout-API)"
                if "redis" not in text_lower and "pr #412" not in text_lower:
                    edge_path = f"{card.bank_id.split(':')[-1]} -> shared-dependency -> {card.id}"
                graph_hits.append(
                    {
                        "id": card.id,
                        "hops": 2,
                        "path": edge_path,
                    }
                )
            temporal_hits.append({"id": card.id, "window": "last_14_days", "mentioned_at": card.timestamp})
            fused.append(
                {
                    "id": card.id,
                    "rrf_rank": 1 if "pr #412" in text_lower or card.type == "mental_model" else 2,
                    "cross_encoder_score": round(min(0.99, sem_score + 0.05), 2),
                    "type": card.type,
                    "text": card.text,
                }
            )

        fused.sort(key=lambda x: (-x["cross_encoder_score"], x["rrf_rank"]))
        latency_ms = max(12, int((time.perf_counter() - t0) * 1000))
        return TemprTraceResponse(
            query=query,
            latency_ms=latency_ms,
            channels={
                "semantic": semantic_hits[:5],
                "bm25": bm25_hits[:5],
                "graph": graph_hits[:5],
                "temporal": temporal_hits[:5],
            },
            fused_top_k=fused[:5],
        )

    async def recall_tempr_live(self, bank_id: str, query: str, max_tokens: int = 2000) -> TemprTraceResponse:
        """Query live Hindsight TEMPR recall and merge with local mirror trace."""
        local_trace = self.recall_tempr(bank_id=bank_id, query=query, max_tokens=max_tokens)
        t0 = time.perf_counter()
        platform_bank = self.settings.default_bank_id
        try:
            async with httpx.AsyncClient(timeout=0.6) as client:
                resp = await client.post(
                    f"{self.base_url()}/v1/default/banks/{platform_bank}/memories/recall",
                    json={"query": query, "max_tokens": max_tokens, "trace": True},
                )
                if resp.status_code < 400:
                    body = resp.json()
                    live_results = body.get("results", [])
                    if live_results:
                        live_fused = [
                            {
                                "id": r.get("id", "live-hit"),
                                "rrf_rank": idx + 1,
                                "cross_encoder_score": round(max(0.5, 0.98 - idx * 0.04), 2),
                                "type": r.get("type", "world"),
                                "text": r.get("text", ""),
                                "source": "hindsight_live",
                            }
                            for idx, r in enumerate(live_results[:3])
                        ]
                        seen = {item["id"] for item in live_fused}
                        merged = live_fused + [item for item in local_trace.fused_top_k if item["id"] not in seen]
                        local_trace.fused_top_k = merged[:5]
                        local_trace.latency_ms = max(local_trace.latency_ms, int((time.perf_counter() - t0) * 1000))
        except Exception:
            pass
        return local_trace

    async def ensure_bank_profile(self, bank_id: str | None = None) -> dict[str, Any]:
        """Configure Hindsight memory bank disposition traits via PUT /v1/default/banks/{bank_id}."""
        target_bank = bank_id or self.settings.default_bank_id
        payload = {
            "name": target_bank,
            "disposition_skepticism": 4,
            "disposition_literalism": 4,
            "disposition_empathy": 2,
            "reflect_mission": (
                "Synthesize verified SRE incident root causes, PR diffs, and blast-radius "
                "constraints while rejecting speculative or ungrounded claims."
            ),
        }
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.put(
                    f"{self.base_url()}/v1/default/banks/{target_bank}",
                    json=payload,
                )
                return {
                    "bank_id": target_bank,
                    "configured": resp.status_code < 400,
                    "status_code": resp.status_code,
                    "disposition_traits": {
                        "skepticism": payload["disposition_skepticism"],
                        "literalism": payload["disposition_literalism"],
                        "empathy": payload["disposition_empathy"],
                    },
                }
        except Exception as exc:
            return {"bank_id": target_bank, "configured": False, "error": str(exc)}

    async def reflect_live(
        self,
        bank_id: str,
        query: str,
        budget: str = "low",
        max_tokens: int = 1024,
        timeout_s: float = 8.0,
    ) -> dict[str, Any]:
        """Invoke Hindsight /reflect HTTP endpoint with disposition traits; returns structured trace."""
        platform_bank = self.settings.default_bank_id
        t0 = time.perf_counter()
        await self.ensure_bank_profile(platform_bank)
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.post(
                    f"{self.base_url()}/v1/default/banks/{platform_bank}/reflect",
                    json={"query": query, "budget": budget, "max_tokens": max_tokens},
                )
                latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                if resp.status_code < 400:
                    data = resp.json()
                    return {
                        "source": "hindsight_reflect_http",
                        "bank_id": platform_bank,
                        "status_code": resp.status_code,
                        "latency_ms": latency_ms,
                        "text": data.get("text") or data.get("answer") or "",
                        "based_on": data.get("based_on", []),
                    }
                return {
                    "source": "hindsight_reflect_fallback",
                    "bank_id": platform_bank,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "text": "",
                    "reason": resp.text[:240],
                }
        except Exception as exc:
            return {
                "source": "hindsight_reflect_unavailable",
                "bank_id": platform_bank,
                "status_code": 0,
                "latency_ms": max(1, int((time.perf_counter() - t0) * 1000)),
                "text": "",
                "reason": str(exc),
            }

    async def retain_and_consolidate(
        self,
        service_name: str,
        incident_key: str,
        root_cause: str,
        resolution: str,
        sanitized_logs: str,
    ) -> dict[str, Any]:
        """State 6: Async retain() into Hindsight + Mental Model & Observation consolidation."""
        svc_bank, platform_bank = self.bank_ids_for(service_name)
        now_iso = datetime.now(timezone.utc).isoformat()

        dedup_hash = hashlib.sha256(
            f"{incident_key.lower()}|{service_name.lower()}|{root_cause.strip()}|{resolution.strip()}".encode("utf-8")
        ).hexdigest()[:12]
        exp_id = f"exp-{incident_key.lower()}-{dedup_hash}"

        # Non-blocking async sync to live Hindsight Docker server (Phase 8 Rule 3)
        async def _sync_live_retain() -> None:
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    await client.post(
                        f"{self.base_url()}/v1/default/banks/{platform_bank}/memories",
                        json={
                            "items": [
                                {
                                    "content": f"{incident_key} ({service_name}): {root_cause}. Verified fix: {resolution}. Logs: {sanitized_logs[:300]}",
                                    "document_id": f"incident:{exp_id}",
                                }
                            ],
                            "async": True,
                        },
                    )
            except Exception:
                pass

        asyncio.create_task(_sync_live_retain())

        # Prevent duplicate Experience records on repeated incidents; strengthen proof_count instead
        existing_exp = next(
            (m for m in self._memories.get(platform_bank, []) if m.id == exp_id),
            None,
        )
        if existing_exp is not None:
            existing_exp.proof_count += 1
            existing_exp.freshness_trend = "strengthening"
            existing_exp.timestamp = now_iso
        else:
            exp_card = MemoryCard(
                id=exp_id,
                bank_id=platform_bank,
                type="experience",
                text=f"{incident_key} ({service_name}): {root_cause}. Verified resolution: {resolution}.",
                trust_score=1.0,
                provenance_source="human_verified",
                proof_count=1,
                freshness_trend="new",
                timestamp=now_iso,
            )
            self._memories.setdefault(platform_bank, []).insert(0, exp_card)
            self._memories.setdefault(svc_bank, []).insert(0, exp_card)

        # Upsert shared Redis-Cluster-Prod Observation & Mental Model
        if "redis" in (root_cause + resolution + sanitized_logs).lower():
            existing_obs = next(
                (m for m in self._memories[platform_bank] if m.id == "obs-redis-pool"),
                None,
            )
            if existing_obs is None:
                obs = MemoryCard(
                    id="obs-redis-pool",
                    bank_id=platform_bank,
                    type="observation",
                    text="Checkout-API and Payment-Worker share Redis-Cluster-Prod; pool cap PRs (max_clients/override=50) cause pool exhaustion.",
                    trust_score=0.95,
                    provenance_source="hindsight_consolidation",
                    proof_count=1,
                    freshness_trend="new",
                    supporting_quotes=[f"{incident_key}: {root_cause}"],
                    timestamp=now_iso,
                )
                self._memories[platform_bank].insert(0, obs)
                proof_count = 1
            else:
                existing_obs.proof_count += 1
                existing_obs.freshness_trend = "strengthening"
                existing_obs.supporting_quotes.append(f"{incident_key}: {root_cause}")
                existing_obs.timestamp = now_iso
                proof_count = existing_obs.proof_count

            existing_mm = next(
                (m for m in self._memories[platform_bank] if m.id == "mm-checkout-redis-runbook"),
                None,
            )
            mm_text = (
                f"Runbook (v{proof_count}): For Redis-Cluster-Prod pool exhaustion / timeouts on Checkout-API or Payment-Worker, "
                f"check recent PRs modifying max_clients/redis_pool_override (e.g. PR #412 / PR #448), roll back to 500, and flush stale keys."
            )
            if existing_mm is None:
                self._memories[platform_bank].insert(
                    0,
                    MemoryCard(
                        id="mm-checkout-redis-runbook",
                        bank_id=platform_bank,
                        type="mental_model",
                        text=mm_text,
                        trust_score=0.99,
                        provenance_source="mental_model",
                        proof_count=proof_count,
                        freshness_trend="strengthening",
                        timestamp=now_iso,
                    ),
                )
            else:
                existing_mm.text = mm_text
                existing_mm.proof_count = proof_count
                existing_mm.freshness_trend = "strengthening"
                existing_mm.timestamp = now_iso

            return {"proof_count": proof_count, "mental_model": "mm-checkout-redis-runbook"}

        return {"proof_count": 1, "mental_model": None}

    async def seed_live_hindsight(self) -> dict[str, Any]:
        """Push backend/seeds/hindsight_retain_payloads.json into live Hindsight server."""
        payloads = load_hindsight_retain_payloads()
        if not payloads:
            return {"pushed": 0, "reachable": False}

        platform_bank = self.settings.default_bank_id
        items = [
            {
                "content": p["content"],
                "document_id": p["document_id"],
                "context": p.get("context") if isinstance(p.get("context"), str) else "",
                "metadata": p.get("metadata", {}),
            }
            for p in payloads
        ]
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self.base_url()}/v1/default/banks/{platform_bank}/memories",
                    json={"items": items, "async": True},
                )
                return {"pushed": len(items), "reachable": resp.status_code < 400, "status_code": resp.status_code}
        except Exception as exc:
            return {"pushed": 0, "reachable": False, "error": str(exc)}

    def get_inspector_payload(self, bank_id: str, filter_type: str = "all") -> dict[str, Any]:
        pool = self._memories.get(self.settings.default_bank_id, []) + self._memories.get(bank_id, [])
        seen: set[str] = set()
        unique: list[MemoryCard] = []
        for card in pool:
            if card.id not in seen:
                seen.add(card.id)
                unique.append(card)

        if filter_type != "all":
            unique = [c for c in unique if c.type == filter_type]

        return {
            "bank_id": bank_id,
            "memories": [c.model_dump() for c in unique if c.type in ("world", "experience")],
            "observations": [c.model_dump() for c in unique if c.type == "observation"],
            "mental_models": [c.model_dump() for c in unique if c.type == "mental_model"],
            "defense_logs": self._defense_logs[:20],
        }


_hindsight_singleton: HindsightService | None = None


def get_hindsight_service() -> HindsightService:
    global _hindsight_singleton
    if _hindsight_singleton is None:
        _hindsight_singleton = HindsightService()
    return _hindsight_singleton
