"""Demo reset & free-tier quota telemetry endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.agent.groq_client import get_groq_gateway
from app.agent.orchestrator import get_orchestrator
from app.data.fault_injector import get_seed_manifest
from app.db.repo import reset_live_demo_db

router = APIRouter(tags=["demo"])


class ResetRequest(BaseModel):
    scenario: str = "checkout_redis_cascade"


@router.post("/api/v1/demo/reset")
@router.post("/api/demo/reset")
async def reset_demo(req: ResetRequest | None = None) -> dict:
    orch = get_orchestrator()
    orch.reset_demo()
    await reset_live_demo_db()
    return {
        "status": "reset_complete",
        "scenario": req.scenario if req else "checkout_redis_cascade",
        "seeded_incidents": 18,
    }


@router.get("/api/v1/telemetry/quota")
async def get_quota_telemetry() -> dict:
    """Return live Free-Tier Token & Rate-Limit Monitor metrics."""
    return get_groq_gateway().telemetry.to_dict()


@router.get("/api/v1/demo/seeds")
@router.get("/api/demo/seeds")
async def get_seeds_status() -> dict:
    """Return inventory, counts, and provenance of backend/seeds/."""
    return get_seed_manifest()


@router.post("/api/v1/demo/seeds/reload")
@router.post("/api/demo/seeds/reload")
async def reload_seeds() -> dict:
    """Reload baseline seed memories from backend/seeds/ into Hindsight/local mirror."""
    orch = get_orchestrator()
    orch.reset_demo()
    live_sync = await orch.hindsight.seed_live_hindsight()
    manifest = get_seed_manifest()
    return {
        "status": "seeds_reloaded",
        "counts": manifest["counts"],
        "hindsight_live_sync": live_sync,
    }


@router.get("/api/v1/eval/benchmark")
async def run_eval_benchmark(use_llm: bool = False) -> dict:
    """Run automated comparative evaluation across INC-01..INC-20 + INC-ADV-01."""
    from app.eval.evaluate_harness import run_benchmark

    return await run_benchmark(use_llm=use_llm)
