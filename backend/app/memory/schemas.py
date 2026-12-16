"""Pydantic schemas for Hindsight 4-network memory and agent triage responses."""

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field


class TriageDecisionSchema(BaseModel):
    """Strict structured output expected from Groq/Gemini triage calls."""

    root_cause_hypothesis: str = Field(..., min_length=5)
    proposed_command: str = Field(..., min_length=2)
    command_args: str = Field(default="")
    expected_outcome: str = Field(..., min_length=5)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    next_agent: Literal["@CodebaseForensics", "@RunbookCommander"] = "@RunbookCommander"


class MemoryCard(BaseModel):
    """Unified 4-network memory card rendered in the Memory Inspector."""

    id: str
    bank_id: str
    type: Literal["world", "experience", "observation", "mental_model"]
    text: str
    trust_score: float = 0.85
    provenance_source: str = "telemetry"
    proof_count: int = 1
    freshness_trend: Literal["new", "strengthening", "stable", "weakening", "stale"] = "new"
    supporting_quotes: list[str] = Field(default_factory=list)
    valid_from: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    valid_to: str | None = None
    superseded_by: str | None = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TemprChannelHit(BaseModel):
    id: str
    score: float
    snippet: str


class TemprTraceResponse(BaseModel):
    """TEMPR 4-channel retrieval breakdown (Semantic, BM25, Graph, Temporal)."""

    query: str
    latency_ms: int
    channels: dict[str, list[dict]]
    fused_top_k: list[dict]
