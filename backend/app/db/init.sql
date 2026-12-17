-- IncidentBrain Master Database Initialization Schema (v3 Reconciled Contract)
-- Target: PostgreSQL 16+ with pgvector

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE SCHEMA IF NOT EXISTS hindsight;

-- ============================================================================
-- LAYER 1: HINDSIGHT-ALIGNED MEMORY & GOVERNANCE SCHEMA
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE memory_type_enum AS ENUM ('world', 'experience', 'observation');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE freshness_trend_enum AS ENUM ('new', 'strengthening', 'stable', 'weakening', 'stale');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE edge_relation_enum AS ENUM ('causal', 'temporal', 'semantic', 'entity');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS memory_banks (
    bank_id                 VARCHAR(128) PRIMARY KEY,
    tenant_id               VARCHAR(64) NOT NULL,
    display_name            VARCHAR(255) NOT NULL,
    disposition_traits      JSONB NOT NULL DEFAULT '{"skepticism": 0.7, "literalism": 0.8, "empathy": 0.3}'::jsonb,
    directives              JSONB NOT NULL DEFAULT '[]'::jsonb,
    memory_defense_enabled  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_memory_banks_tenant ON memory_banks(tenant_id);

CREATE TABLE IF NOT EXISTS memories (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    type                    memory_type_enum NOT NULL,
    text                    TEXT NOT NULL,
    embedding               VECTOR(384),
    tsv                     TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    context                 JSONB DEFAULT '{}'::jsonb,
    document_id             VARCHAR(255),
    mentioned_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_from              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_to                TIMESTAMPTZ,
    superseded_by           UUID REFERENCES memories(id),
    trust_score             REAL NOT NULL DEFAULT 0.70 CHECK (trust_score >= 0.0 AND trust_score <= 1.0),
    provenance_source       VARCHAR(128) NOT NULL,
    human_verified          BOOLEAN NOT NULL DEFAULT FALSE,
    access_count            INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (bank_id, document_id)
);

CREATE INDEX IF NOT EXISTS idx_memories_embedding ON memories USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_memories_tsv ON memories USING gin (tsv);
CREATE INDEX IF NOT EXISTS idx_memories_bank_temporal ON memories (bank_id, valid_from, valid_to, mentioned_at);

CREATE TABLE IF NOT EXISTS entities (
    entity_id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    canonical_name          VARCHAR(255) NOT NULL,
    entity_type             VARCHAR(64) NOT NULL,
    aliases                 TEXT[] NOT NULL DEFAULT '{}',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (bank_id, canonical_name)
);

CREATE TABLE IF NOT EXISTS entity_edges (
    edge_id                 UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    src_entity              UUID NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    dst_entity              UUID NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    relation_type           edge_relation_enum NOT NULL,
    weight                  REAL NOT NULL DEFAULT 1.0,
    valid_from              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_to                TIMESTAMPTZ,
    source_memory_id        UUID REFERENCES memories(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_entity_edges_src ON entity_edges(bank_id, src_entity, relation_type);
CREATE INDEX IF NOT EXISTS idx_entity_edges_dst ON entity_edges(bank_id, dst_entity, relation_type);

CREATE TABLE IF NOT EXISTS observations_evidence (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    observation_id          UUID NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    source_memory_id        UUID NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    supporting_quote        TEXT NOT NULL,
    proof_count             INTEGER NOT NULL DEFAULT 1,
    freshness_trend         freshness_trend_enum NOT NULL DEFAULT 'new',
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mental_models (
    model_id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    slug                    VARCHAR(128) NOT NULL,
    question                TEXT NOT NULL,
    standing_answer         TEXT NOT NULL,
    last_refreshed_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stale                   BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (bank_id, slug)
);

-- ============================================================================
-- LAYER 2: INCIDENTBRAIN APPLICATION, AUDIT & DEMO TABLES
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE incident_status_enum AS ENUM (
        'INGESTED_AND_SCRUBBED',
        'TRIAGING',
        'INVESTIGATING',
        'AWAITING_HITL',
        'EXECUTED_AND_VERIFIED',
        'CONSOLIDATING',
        'RESOLVED',
        'FAILED_REMEDIATION'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE agent_mode_enum AS ENUM ('stateless', 'hindsight');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS incidents (
    incident_id             UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    external_key            VARCHAR(32) NOT NULL UNIQUE,
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id),
    service_name            VARCHAR(128) NOT NULL,
    severity                VARCHAR(16) NOT NULL,
    title                   VARCHAR(255) NOT NULL,
    symptom_summary         TEXT NOT NULL,
    raw_logs                TEXT NOT NULL,
    sanitized_logs          TEXT,
    recent_pr_diff          TEXT,
    metrics_snapshot        JSONB NOT NULL DEFAULT '{}'::jsonb,
    status                  incident_status_enum NOT NULL DEFAULT 'INGESTED_AND_SCRUBBED',
    agent_mode              agent_mode_enum NOT NULL DEFAULT 'hindsight',
    root_cause_actual       TEXT,
    resolution_actual       TEXT,
    mttr_seconds            INTEGER,
    human_corrections_count INTEGER NOT NULL DEFAULT 0,
    occurred_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at             TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS incident_events (
    event_id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id             UUID NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    step_index              INTEGER NOT NULL,
    actor                   VARCHAR(64) NOT NULL,
    event_type              VARCHAR(64) NOT NULL,
    payload                 JSONB NOT NULL,
    latency_ms              INTEGER,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS remediation_actions (
    action_id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id             UUID NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    proposed_command        TEXT NOT NULL,
    blast_radius            VARCHAR(32) NOT NULL,
    requires_hitl           BOOLEAN NOT NULL DEFAULT TRUE,
    approved_by             VARCHAR(128),
    execution_status        VARCHAR(32) NOT NULL DEFAULT 'pending',
    expected_outcome        TEXT,
    actual_outcome          TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS memory_defense_logs (
    log_id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id),
    incident_id             UUID REFERENCES incidents(incident_id) ON DELETE SET NULL,
    pattern_matched         VARCHAR(128) NOT NULL,
    redacted_placeholder    VARCHAR(128) NOT NULL,
    original_snippet_hash   CHAR(64) NOT NULL,
    action_taken            VARCHAR(32) NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- NATIVE POSTGRESQL ROW-LEVEL SECURITY (RLS) MULTI-TENANT ISOLATION
-- ============================================================================

DO $$ BEGIN
    CREATE ROLE incidentbrain_app LOGIN PASSWORD 'incidentbrain_app'
        NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE OR REPLACE FUNCTION incidentbrain_current_org() RETURNS TEXT AS $$
    SELECT NULLIF(current_setting('app.current_org_id', true), '');
$$ LANGUAGE SQL STABLE;

GRANT USAGE ON SCHEMA public TO incidentbrain_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO incidentbrain_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO incidentbrain_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO incidentbrain_app;

ALTER TABLE memory_banks ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_banks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_memory_banks_org ON memory_banks;
CREATE POLICY rls_memory_banks_org ON memory_banks
    USING (tenant_id = incidentbrain_current_org())
    WITH CHECK (tenant_id = incidentbrain_current_org());

ALTER TABLE memories ENABLE ROW LEVEL SECURITY;
ALTER TABLE memories FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_memories_org ON memories;
CREATE POLICY rls_memories_org ON memories
    USING (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%')
    WITH CHECK (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%');

ALTER TABLE mental_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE mental_models FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_mental_models_org ON mental_models;
CREATE POLICY rls_mental_models_org ON mental_models
    USING (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%')
    WITH CHECK (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%');

ALTER TABLE incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE incidents FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_incidents_org ON incidents;
CREATE POLICY rls_incidents_org ON incidents
    USING (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%')
    WITH CHECK (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%');

ALTER TABLE incident_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_incident_events_org ON incident_events;
CREATE POLICY rls_incident_events_org ON incident_events
    USING (
        EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.incident_id = incident_events.incident_id
              AND i.bank_id LIKE 'org:' || incidentbrain_current_org() || ':%'
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.incident_id = incident_events.incident_id
              AND i.bank_id LIKE 'org:' || incidentbrain_current_org() || ':%'
        )
    );

ALTER TABLE remediation_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE remediation_actions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_remediation_actions_org ON remediation_actions;
CREATE POLICY rls_remediation_actions_org ON remediation_actions
    USING (
        EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.incident_id = remediation_actions.incident_id
              AND i.bank_id LIKE 'org:' || incidentbrain_current_org() || ':%'
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.incident_id = remediation_actions.incident_id
              AND i.bank_id LIKE 'org:' || incidentbrain_current_org() || ':%'
        )
    );

ALTER TABLE memory_defense_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_defense_logs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_memory_defense_logs_org ON memory_defense_logs;
CREATE POLICY rls_memory_defense_logs_org ON memory_defense_logs
    USING (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%')
    WITH CHECK (bank_id LIKE 'org:' || incidentbrain_current_org() || ':%');
