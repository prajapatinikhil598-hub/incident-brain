"""SQLAlchemy ORM models for IncidentBrain Layer 1 & Layer 2."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum as SQLEnum, ForeignKey, Integer, JSON, REAL, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class MemoryBank(Base):
    __tablename__ = "memory_banks"

    bank_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    disposition_traits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    directives: Mapped[list[str]] = mapped_column(JSON, default=list)
    memory_defense_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class MemoryRecord(Base):
    __tablename__ = "memories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bank_id: Mapped[str] = mapped_column(String(128), ForeignKey("memory_banks.bank_id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    document_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mentioned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    trust_score: Mapped[float] = mapped_column(REAL, default=0.70)
    provenance_source: Mapped[str] = mapped_column(String(128), nullable=False)
    human_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    access_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class MentalModel(Base):
    __tablename__ = "mental_models"

    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bank_id: Mapped[str] = mapped_column(String(128), ForeignKey("memory_banks.bank_id", ondelete="CASCADE"))
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    standing_answer: Mapped[str] = mapped_column(Text, nullable=False)
    last_refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)


class Incident(Base):
    __tablename__ = "incidents"

    incident_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_key: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    bank_id: Mapped[str] = mapped_column(String(128), ForeignKey("memory_banks.bank_id"))
    service_name: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    symptom_summary: Mapped[str] = mapped_column(Text, nullable=False)
    raw_logs: Mapped[str] = mapped_column(Text, nullable=False)
    sanitized_logs: Mapped[str | None] = mapped_column(Text, nullable=True)
    recent_pr_diff: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(
        SQLEnum(
            "INGESTED_AND_SCRUBBED",
            "TRIAGING",
            "INVESTIGATING",
            "AWAITING_HITL",
            "EXECUTED_AND_VERIFIED",
            "CONSOLIDATING",
            "RESOLVED",
            "FAILED_REMEDIATION",
            name="incident_status_enum",
            create_type=False,
        ),
        default="INGESTED_AND_SCRUBBED",
    )
    agent_mode: Mapped[str] = mapped_column(
        SQLEnum("stateless", "hindsight", name="agent_mode_enum", create_type=False),
        default="hindsight",
    )
    root_cause_actual: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_actual: Mapped[str | None] = mapped_column(Text, nullable=True)
    mttr_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    human_corrections_count: Mapped[int] = mapped_column(Integer, default=0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("incidents.incident_id", ondelete="CASCADE"))
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class RemediationAction(Base):
    __tablename__ = "remediation_actions"

    action_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("incidents.incident_id", ondelete="CASCADE"))
    proposed_command: Mapped[str] = mapped_column(Text, nullable=False)
    blast_radius: Mapped[str] = mapped_column(String(32), nullable=False)
    requires_hitl: Mapped[bool] = mapped_column(Boolean, default=True)
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    execution_status: Mapped[str] = mapped_column(String(32), default="pending")
    expected_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class MemoryDefenseLog(Base):
    __tablename__ = "memory_defense_logs"

    log_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bank_id: Mapped[str] = mapped_column(String(128), ForeignKey("memory_banks.bank_id"))
    incident_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("incidents.incident_id", ondelete="SET NULL"), nullable=True)
    pattern_matched: Mapped[str] = mapped_column(String(128), nullable=False)
    redacted_placeholder: Mapped[str] = mapped_column(String(128), nullable=False)
    original_snippet_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    action_taken: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
