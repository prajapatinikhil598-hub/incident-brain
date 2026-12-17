"""Memory Inspector & TEMPR 4-channel trace endpoints."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import assert_bank_in_org, resolve_org_id
from app.memory.hindsight_svc import get_hindsight_service

router = APIRouter(prefix="/api/v1/memory", tags=["memory"])


class RecallTraceRequest(BaseModel):
    query: str
    max_tokens: int = 2000


class ReflectRequest(BaseModel):
    query: str
    budget: str = "low"
    max_tokens: int = 1024


@router.get("/{bank_id:path}/inspector")
async def get_inspector(
    bank_id: str,
    type: str = Query(default="all"),
    org_id: str = Depends(resolve_org_id),
) -> dict:
    assert_bank_in_org(bank_id, org_id)
    svc = get_hindsight_service()
    return svc.get_inspector_payload(bank_id=bank_id, filter_type=type)


@router.post("/{bank_id:path}/recall-trace")
async def recall_trace(
    bank_id: str,
    req: RecallTraceRequest,
    org_id: str = Depends(resolve_org_id),
) -> dict:
    assert_bank_in_org(bank_id, org_id)
    svc = get_hindsight_service()
    trace = await svc.recall_tempr_live(bank_id=bank_id, query=req.query, max_tokens=req.max_tokens)
    return trace.model_dump()


@router.post("/{bank_id:path}/reflect")
async def reflect_memory(
    bank_id: str,
    req: ReflectRequest,
    org_id: str = Depends(resolve_org_id),
) -> dict:
    assert_bank_in_org(bank_id, org_id)
    svc = get_hindsight_service()
    return await svc.reflect_live(
        bank_id=bank_id,
        query=req.query,
        budget=req.budget,
        max_tokens=req.max_tokens,
    )


@router.get("/{bank_id:path}/profile")
async def get_or_sync_bank_profile(
    bank_id: str,
    org_id: str = Depends(resolve_org_id),
) -> dict:
    assert_bank_in_org(bank_id, org_id)
    svc = get_hindsight_service()
    return await svc.ensure_bank_profile(bank_id=bank_id)
