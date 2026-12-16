# IncidentBrain — Complete Technical Architecture & Team Implementation Blueprint (v2)

**Event:** HackwithHyderabad 4.0 — *"AI Agents That Learn Using Hindsight"*  
**Date & Venue:** December 18, 2026 · Microsoft Office Hyderabad (**Offline**)  
**Project:** IncidentBrain  
**Status Note:** ~25 hours remain until the event begins (as of Dec 16, 2026, ~11:06 PM IST). *The exact project submission deadline is not yet confirmed and will be locked in once announced on-site.*  
*Source of Truth: Technical Research & Winning Strategy Report (`IncidentBrain`)*

## Team & Role Ownership (4 Builders)

| Member | Role | Primary Engineering Ownership |
| :--- | :--- | :--- |
| **Uttam Maurya** | Team Leader | System Architecture, FastAPI Orchestrator (`orchestrator.py`), Hindsight Integration (`retain`/`recall`/`reflect` + MCP), Pitch & 60s Live Demo Lead |
| **Rangesh Gupta** | Member | PostgreSQL + `pgvector` Schema, `seed_incidentbrain.sql` (`INC-01`–`INC-18`), Fault Injector (`INC-19`–`INC-20`), `POST /api/v1/demo/reset` |
| **Nikhil Prajapati** | Member | Groq LLM Wrapper (`groq_client.py` + Pydantic retry/fallback), Read-Only Diagnostic Tools, HITL Gate, & Memory Defense Audit Logger |
| **Karan Rathod** | Member | Next.js Split-Screen UI (`IncidentConsole.tsx`, `MemoryInspector.tsx`, `TemprTracePanel.tsx`, `DemoScorecard.tsx`), SSE Streaming, & Demo Video |

---

## 1. Complete Database Schema (PostgreSQL + `pgvector`)

IncidentBrain uses a **single-engine PostgreSQL + `pgvector` architecture** (aligned with Hindsight's production storage model) to eliminate cross-database consistency bugs. The schema is divided into two logical layers:
1. **Hindsight Core Memory Tables** (managed by Hindsight / `pg0` or external Postgres, shown here for full schema transparency and direct read-only inspection).
2. **IncidentBrain Application & Telemetry Tables** (managed by FastAPI/SQLAlchemy/Alembic, linked via `bank_id` and `document_id`).

```sql
-- Extensions required
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgvector";

-- ============================================================================
-- LAYER 1: HINDSIGHT-ALIGNED MEMORY & GOVERNANCE SCHEMA
-- ============================================================================

CREATE TYPE memory_type_enum AS ENUM ('world', 'experience', 'observation');
CREATE TYPE freshness_trend_enum AS ENUM ('new', 'strengthening', 'stable', 'weakening', 'stale');
CREATE TYPE edge_relation_enum AS ENUM ('causal', 'temporal', 'semantic', 'entity');

CREATE TABLE memory_banks (
    bank_id                 VARCHAR(128) PRIMARY KEY, -- e.g., 'org:acme:service:checkout'
    tenant_id               VARCHAR(64) NOT NULL,
    display_name            VARCHAR(255) NOT NULL,
    disposition_traits      JSONB NOT NULL DEFAULT '{"skepticism": 0.6, "literalism": 0.7, "empathy": 0.4}'::jsonb,
    directives              JSONB NOT NULL DEFAULT '[]'::jsonb, -- Hard rules injected into reflect()
    memory_defense_enabled  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_memory_banks_tenant ON memory_banks(tenant_id);

CREATE TABLE memories (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    type                    memory_type_enum NOT NULL,
    text                    TEXT NOT NULL,
    embedding               VECTOR(384), -- hs-embed-1 (112M) 384-d vector
    tsv                     TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED, -- BM25 / FTS
    context                 JSONB DEFAULT '{}'::jsonb,
    document_id             VARCHAR(255), -- Upsert key for mutable state (e.g., 'config:checkout-api')
    mentioned_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_from              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_to                TIMESTAMPTZ, -- NULL = currently valid; set when superseded
    superseded_by           UUID REFERENCES memories(id),
    trust_score             REAL NOT NULL DEFAULT 0.70 CHECK (trust_score >= 0.0 AND trust_score <= 1.0),
    provenance_source       VARCHAR(128) NOT NULL, -- 'human_verified' | 'telemetry' | 'agent_action'
    human_verified          BOOLEAN NOT NULL DEFAULT FALSE,
    access_count            INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (bank_id, document_id)
);

-- HNSW index for sub-linear semantic search + GIN index for BM25 keyword search
CREATE INDEX idx_memories_embedding ON memories USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_memories_tsv ON memories USING gin (tsv);
CREATE INDEX idx_memories_bank_temporal ON memories (bank_id, valid_from, valid_to, mentioned_at);

CREATE TABLE entities (
    entity_id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    canonical_name          VARCHAR(255) NOT NULL, -- e.g., 'Redis-Cluster-Prod', 'Checkout-API'
    entity_type             VARCHAR(64) NOT NULL,  -- 'service' | 'datastore' | 'pr' | 'config_key' | 'error_code'
    aliases                 TEXT[] NOT NULL DEFAULT '{}',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (bank_id, canonical_name)
);

CREATE TABLE entity_edges (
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

CREATE INDEX idx_entity_edges_src ON entity_edges(bank_id, src_entity, relation_type);
CREATE INDEX idx_entity_edges_dst ON entity_edges(bank_id, dst_entity, relation_type);

CREATE TABLE observations_evidence (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    observation_id          UUID NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    source_memory_id        UUID NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    supporting_quote        TEXT NOT NULL,
    proof_count             INTEGER NOT NULL DEFAULT 1,
    freshness_trend         freshness_trend_enum NOT NULL DEFAULT 'new',
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE mental_models (
    model_id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id) ON DELETE CASCADE,
    slug                    VARCHAR(128) NOT NULL, -- e.g., 'checkout-api-runbook'
    question                TEXT NOT NULL,         -- e.g., 'How do we triage Checkout-API 503 & Redis pool issues?'
    standing_answer         TEXT NOT NULL,         -- Pre-computed Markdown runbook (0ms LLM read)
    last_refreshed_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stale                   BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (bank_id, slug)
);

-- ============================================================================
-- LAYER 2: INCIDENTBRAIN APPLICATION, AUDIT & DEMO TABLES
-- ============================================================================

CREATE TYPE incident_status_enum AS ENUM ('open', 'investigating', 'awaiting_approval', 'resolved', 'failed');
CREATE TYPE agent_mode_enum AS ENUM ('stateless', 'hindsight');

CREATE TABLE incidents (
    incident_id             UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    external_key            VARCHAR(32) NOT NULL UNIQUE, -- e.g., 'INC-101'
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id),
    service_name            VARCHAR(128) NOT NULL,
    severity                VARCHAR(16) NOT NULL, -- 'SEV-1' | 'SEV-2' | 'SEV-3'
    title                   VARCHAR(255) NOT NULL,
    symptom_summary         TEXT NOT NULL,
    raw_logs                TEXT NOT NULL,
    recent_pr_diff          TEXT,
    metrics_snapshot        JSONB NOT NULL DEFAULT '{}'::jsonb,
    status                  incident_status_enum NOT NULL DEFAULT 'open',
    agent_mode              agent_mode_enum NOT NULL DEFAULT 'hindsight',
    root_cause_actual       TEXT, -- Ground truth for eval / demo scoring
    resolution_actual       TEXT,
    mttr_seconds            INTEGER,
    human_corrections_count INTEGER NOT NULL DEFAULT 0,
    occurred_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at             TIMESTAMPTZ
);

CREATE TABLE incident_events (
    event_id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id             UUID NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    step_index              INTEGER NOT NULL,
    actor                   VARCHAR(64) NOT NULL, -- 'agent' | 'engineer' | 'hindsight' | 'memory_defense'
    event_type              VARCHAR(64) NOT NULL, -- 'mental_model_boot' | 'tempr_recall' | 'tool_call' | 'hitl_request' | 'human_correction' | 'retain_async'
    payload                 JSONB NOT NULL,
    latency_ms              INTEGER,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE remediation_actions (
    action_id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    incident_id             UUID NOT NULL REFERENCES incidents(incident_id) ON DELETE CASCADE,
    proposed_command        TEXT NOT NULL,
    blast_radius            VARCHAR(32) NOT NULL, -- 'read_only' | 'low' | 'high'
    requires_hitl           BOOLEAN NOT NULL DEFAULT TRUE,
    approved_by             VARCHAR(128),
    execution_status        VARCHAR(32) NOT NULL DEFAULT 'pending', -- 'pending' | 'approved' | 'rejected' | 'succeeded' | 'failed'
    expected_outcome        TEXT, -- AdMem-style expectation
    actual_outcome          TEXT, -- AdMem-style outcome
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE memory_defense_logs (
    log_id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    bank_id                 VARCHAR(128) NOT NULL REFERENCES memory_banks(bank_id),
    incident_id             UUID REFERENCES incidents(incident_id) ON DELETE SET NULL,
    pattern_matched         VARCHAR(128) NOT NULL, -- e.g., 'github_token', 'aws_access_key', 'prompt_injection'
    redacted_placeholder    VARCHAR(128) NOT NULL, -- e.g., '[REDACTED:github_token]'
    original_snippet_hash   CHAR(64) NOT NULL,     -- SHA-256 hash for audit without storing secret
    action_taken            VARCHAR(32) NOT NULL,  -- 'redacted' | 'blocked'
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 2. FastAPI Backend Architecture

The FastAPI backend acts as the **orchestration, safety, and streaming gateway** between the Next.js split-screen UI, **Groq** inference (`openai/gpt-oss-120b` or `qwen/qwen3-32b`), **Band AI** tooling, and the **Hindsight Memory Server** (`http://localhost:8888`).

### Core Architectural Patterns
1. **Before/After Mode Switcher (`agent_mode: stateless | hindsight`)**:
   - **Stateless Mode**: Bypasses Hindsight completely. Sends only the raw alert + logs to Groq. Demonstrates session amnesia (suggests generic pod restart, misses PR/config drift).
   - **Hindsight Mode**:
     1. **Zero-Latency Boot**: Reads pre-computed `Mental Models` directly from Postgres/Hindsight (`0ms` LLM overhead).
     2. **TEMPR Recall (`100–600ms`)**: Calls `client.recall(bank_id, query, max_tokens=2000)` to fetch 4-channel fused memories (Semantic, BM25, Graph, Temporal).
     3. **Groq Triage & Tool Resilience**: Calls Groq with strict Pydantic tool schemas + automatic JSON-mode retry/fallback if an OSS model emits malformed tool-call JSON.
     4. **Blast-Radius & HITL Gate**: Read-only diagnostics (`get_pr_diff`, `check_redis_pool`) execute autonomously; state-mutating actions (`rollback_config`, `flush_stale_keys`) pause and emit an SSE `hitl_request` event.
     5. **Async Learning Loop (`retain()`)**: Immediately after returning the response or receiving human correction, a FastAPI `BackgroundTask` runs `client.retain(...)` with **Memory Defense** enabled, then polls/triggers Observation & Mental Model updates and pushes a live SSE `memory_updated` event to the Memory Inspector.

### Request / Execution Flow
```
Next.js UI ──(POST /api/incidents/{id}/triage)──► FastAPI Orchestrator
                                                      │
        ┌───[IF mode == 'hindsight']──────────────────┤
        ▼                                             ▼
 1. Read Mental Models (0ms)                   [IF mode == 'stateless']
 2. TEMPR recall() (100-600ms)                 Skip Hindsight; raw logs only
        │                                             │
        └──────────────────┬──────────────────────────┘
                           ▼
 3. Groq LLM Reasoning (with Pydantic retry wrapper)
 4. Read-only Diagnostics (autonomous) / Mutating Fix (HITL Gate)
 5. Stream SSE Events (triage_step, hitl_request, memory_defense_hit)
 6. BackgroundTask: async client.retain(World + Experience + Outcome)
                    ──► Hindsight Consolidation ──► SSE (memory_updated)
```

---

## 3. Hindsight Memory Schema

IncidentBrain enforces a strict **Pydantic-validated Hindsight Memory Schema** so every `retain()` call maps cleanly into Hindsight's four biomimetic networks, preserves provenance, and supports OWASP ASI06 write-gating.

### 3.1 Bank Configuration (`bank_id` Isolation)
*   **Naming Convention**: `org:{org_id}:service:{service_name}` (e.g., `org:acme:service:checkout-api` or `org:acme:platform:core` for cross-service dependency graphs).
*   **Disposition Traits**: `{"skepticism": 0.7, "literalism": 0.8, "empathy": 0.3}` (high literalism and skepticism prevent the agent from hallucinating fixes without evidence).
*   **Directives**: `["Never recommend restarting a stateful database without checking connection pool metrics first.", "Always correlate 503 spikes with PRs merged in the last 24 hours."]`

### 3.2 Structured Fact Payloads for `retain()`
1. **World Fact (`type: "world"`)** — Objective topology, deploys, and config state (uses `document_id` for clean upserts):
   ```json
   {
     "bank_id": "org:acme:platform:core",
     "document_id": "topology:checkout-api:redis",
     "content": "Checkout-API and Payment-Worker both depend on Redis-Cluster-Prod. PR #412 on 2026-12-01 lowered Redis max_clients from 500 to 50.",
     "context": {"source": "github_pr_412", "provenance": "telemetry", "trust_score": 0.95},
     "timestamp": "2026-12-01T14:20:00Z"
   }
   ```
2. **Experience Fact (`type: "experience"`)** — First-person record of what the agent tried, expectation vs. actual outcome (AdMem pattern):
   ```json
   {
     "bank_id": "org:acme:platform:core",
     "content": "During INC-101 (Checkout-API 503), I tried restarting the Checkout-API pod, expecting 503s to clear, but it FAILED. Engineer corrected me: PR #412 lowered Redis max_clients to 50; rolling back max_clients and flushing stale keys resolved the outage in 45s.",
     "context": {"incident_id": "INC-101", "outcome": "resolved_after_correction", "human_verified": true, "trust_score": 1.0},
     "timestamp": "2026-12-01T15:05:00Z"
   }
   ```
3. **Observation (`type: "observation"`, auto-consolidated by Hindsight)**:
   - Synthesized text: *"Checkout-API 503s and Payment-Worker timeouts correlate with Redis-Cluster-Prod max_clients saturation following config PRs."*
   - Metadata: `proof_count: 2`, `freshness_trend: "strengthening"`, `supporting_quotes: ["PR #412 lowered Redis max_clients...", "Payment-Worker timeout traced to Redis pool exhaustion..."]`.
4. **Mental Model (`slug: "checkout-redis-runbook"`)**:
   - Standing Markdown runbook rewritten by Hindsight in the background, queried at `0ms` LLM latency on incident boot.

---

## 4. API Contracts

All endpoints live under `/api/v1` and return JSON (or `text/event-stream` for live triage/memory streaming).

| Method & Path | Purpose | Request Body / Params | Response Summary |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/incidents` | Ingest or trigger a synthetic incident | `{"external_key": "INC-101", "service_name": "checkout-api", "agent_mode": "hindsight"}` | `201 Created` with `incident_id`, `status: "open"` |
| `POST /api/v1/incidents/{id}/triage` | Start agent triage (Stateless or Hindsight) | `{"agent_mode": "stateless" \| "hindsight", "bank_id": "org:acme:platform:core"}` | `202 Accepted` with `stream_url` |
| `GET /api/v1/incidents/{id}/stream` | SSE stream of triage steps & memory events | Query: `last_event_id` | SSE events: `mental_model_boot`, `tempr_recall`, `tool_call`, `hitl_request`, `memory_defense_hit`, `memory_updated` |
| `POST /api/v1/incidents/{id}/feedback` | Submit engineer correction or HITL approval | `{"action_id": "uuid", "approved": true, "correction_note": "Rollback PR #412 max_clients"}` | `200 OK` + triggers async `retain()` |
| `GET /api/v1/memory/{bank_id}/inspector` | Fetch full Memory Inspector state | Query: `type=all\|world\|experience\|observation\|mental_model` | `{ "memories": [...], "observations": [...], "mental_models": [...], "defense_logs": [...] }` |
| `POST /api/v1/memory/{bank_id}/recall-trace` | Run TEMPR debug query for Inspector UI | `{"query": "Payment-Worker timeout", "max_tokens": 2000}` | Returns 4-channel scores (`semantic`, `bm25`, `graph`, `temporal`), `rrf_rank`, `rerank_score` |
| `POST /api/v1/demo/reset` | Reset demo bank to clean pre-demo state | `{"scenario": "checkout_redis_cascade"}` | `200 OK` (restores seeded 18 baseline incidents, clears INC-101/INC-102) |

### Example `POST /api/v1/memory/{bank_id}/recall-trace` Response
```json
{
  "query": "Payment-Worker timeout Redis",
  "latency_ms": 184,
  "channels": {
    "semantic": [{"id": "mem-1", "score": 0.89, "snippet": "Checkout-API 503 caused by Redis max_clients..."}],
    "bm25":     [{"id": "mem-2", "score": 14.2, "snippet": "PR #412 max_clients=50 ERR_POOL_EXHAUSTED"}],
    "graph":    [{"id": "mem-3", "hops": 2, "path": "Payment-Worker -> Redis-Cluster-Prod -> PR #412"}],
    "temporal": [{"id": "mem-2", "window": "last_14_days", "mentioned_at": "2026-12-01T15:05:00Z"}]
  },
  "fused_top_k": [
    {"id": "mem-2", "rrf_rank": 1, "cross_encoder_score": 0.96, "type": "experience"}
  ]
}
```

---

## 5. Project Folder Structure

```text
incidentbrain/
├── docker-compose.yml              # FastAPI + Next.js + Hindsight (pgvector)
├── .env.example                    # GROQ_API_KEY, HINDSIGHT_BASE_URL, BANK_ID
├── backend/
│   ├── pyproject.toml              # fastapi, hindsight-client, groq, pydantic, sqlalchemy
│   ├── app/
│   │   ├── main.py                 # FastAPI app + CORS + SSE routes
│   │   ├── config.py               # Settings & bank disposition config
│   │   ├── db/
│   │   │   ├── models.py           # SQLAlchemy models (Layer 2 + read-only Layer 1)
│   │   │   └── session.py          # Async Postgres engine
│   │   ├── agent/
│   │   │   ├── orchestrator.py     # Stateless vs Hindsight triage loop
│   │   │   ├── groq_client.py      # Groq wrapper with strict schema retry/fallback
│   │   │   ├── tools.py            # Read-only diagnostics + HITL-gated mutators
│   │   │   └── memory_defense.py   # Local pre-check + Hindsight Memory Defense sync
│   │   ├── memory/
│   │   │   ├── hindsight_svc.py    # Wrapper for retain (async), recall, reflect, mental_models
│   │   │   └── schemas.py          # Pydantic schemas for World/Experience/Observation
│   │   ├── api/
│   │   │   ├── incidents.py        # Incident & feedback endpoints
│   │   │   ├── memory.py           # Memory Inspector & TEMPR trace endpoints
│   │   │   └── demo.py             # One-click Reset / Replay & Fault Injector trigger
│   │   └── data/
│   │       ├── seed_incidents.json # 20 synthetic incidents
│   │       └── fault_injector.py   # Simulates live logs, PR diffs, and leaked tokens
├── frontend/
│   ├── package.json                # Next.js 15, React, Tailwind, Lucide, Recharts/ReactFlow
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx            # Split-Screen Incident Console + Memory Inspector
│   │   │   └── layout.tsx
│   │   ├── components/
│   │   │   ├── IncidentConsole.tsx # Left pane: Before/After toggle, logs, HITL approval
│   │   │   ├── MemoryInspector.tsx # Right pane: 4-tab Hindsight Memory Inspector
│   │   │   ├── TemprTracePanel.tsx # 4-channel Semantic/BM25/Graph/Temporal breakdown
│   │   │   ├── ProofCountBadge.tsx # Observation proof_count + freshness trend badge
│   │   │   ├── MemoryDefenseLog.tsx# Redacted secrets counter & diff viewer
│   │   │   └── DemoScorecard.tsx   # MTTR & human-correction comparison bar
│   │   └── lib/
│   │       └── sse-client.ts       # Real-time EventSource hook
└── docs/
    ├── ARCHITECTURE.md
    └── DEMO_SCRIPT.md
```

---

## 6. Next.js Frontend Architecture

The frontend is a **split-screen observability workbench** engineered specifically to make Hindsight's learning curve unmistakable in a 60-second live demo:

*   **Top Command Bar**:
    *   **Mode Toggle**: `[ Stateless Agent (No Memory) ]` vs. `[ IncidentBrain (Hindsight) ]`
    *   **Scenario Launcher**: `Trigger Incident 1 (Checkout-API 503)` | `Trigger Incident 2 (Payment-Worker Timeout)` | `Reset Demo`
    *   **Live Scorecard Pill**: `MTTR: 18m → 45s` | `Corrections: 1 → 0` | `Secrets Redacted: 2`
*   **Left Pane (`IncidentConsole.tsx` — 45% width)**:
    *   Displays the active alert, streaming raw logs (highlighting leaked tokens before redaction), recent GitHub PR diff, and step-by-step agent reasoning.
    *   **HITL Approval Card**: When the agent proposes a mutating fix, renders `[ Approve & Execute ]` or `[ Provide Human Correction ]` (which triggers `POST /feedback` and async `retain()`).
*   **Right Pane (`MemoryInspector.tsx` — 55% width)**:
    *   Subscribes to `/api/v1/incidents/{id}/stream` via `EventSource` so judges watch memories form, proof counts increment, and Mental Models rewrite in real time without page refreshes.

---

## 7. Memory Inspector Screen Design

The Memory Inspector turns Hindsight's backend into a transparent, visual dashboard with four dedicated tabs/panels:

1. **Four-Network Stream**: Color-coded cards for **World Facts** (blue), **Experiences** (amber, showing `Expected vs. Actual` outcome), **Observations** (purple), and **Mental Models** (emerald). Each card displays `trust_score`, `provenance_source`, and `valid_from`.
2. **Proof-Count & Freshness Tracker**: Highlights consolidated Observations with an animated counter (`proof_count: 1 → 2`), freshness badge (`new` → `strengthening`), and expandable **supporting quotes** linked back to source incidents.
3. **TEMPR Retrieval Trace**: Visualizes the 4 parallel search channels (**Semantic**, **BM25**, **Graph**, **Temporal**) side by side for the current query, showing exact channel scores, RRF fused rank, and `hs-rerank-1` cross-encoder score—proving how **Graph + BM25** caught `PR #412` when pure vector search missed it.
4. **Memory Defense Audit Log**: Displays a live shield counter and side-by-side redaction diff (e.g., `ghp_9x8F...` → `[REDACTED:github_token]`), proving OWASP ASI06 / secret protection at `retain()` time.

---

## 8. Synthetic Incident Dataset (20 Incidents)

This 20-incident dataset provides realistic multi-service telemetry, recurring root causes (to build `proof_count` and Mental Models), temporal drift, and intentional secret leaks to trigger **Memory Defense**.

| ID | Service | Symptom / Error Code | Root Cause | Fix / Outcome | Hindsight Lesson & Security Flag |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **INC-01** | `auth-service` | `HTTP 401` spike after key rotation | Stale JWKS cache TTL (`3600s`) | Flush Redis JWKS key; set TTL `60s` | World Fact: `auth-service` caches JWKS in Redis |
| **INC-02** | `orders-api` | `DeadlockDetected` on `orders` table | Unindexed `user_id` migration | Add concurrent index on `orders(user_id)` | Experience: DB restart failed; index succeeded |
| **INC-03** | `media-worker` | `OOMKilled` (Exit 137) | Unbounded Pillow image resize | Cap worker memory + stream chunks | Observation: `media-worker` OOMs on >25MB uploads |
| **INC-04** | `search-svc` | `HTTP 429` from vector store | Missing client-side rate limiter | Enable exponential backoff + jitter | Procedural rule added to `search-svc` Mental Model |
| **INC-05** | `billing-cron` | Duplicate invoice emails sent | Missing idempotency key on retry | Add `invoice_id` lock in Postgres | Experience: Cron retry without lock causes dupes |
| **INC-06** | `k8s-ingress` | `502 Bad Gateway` on `/v2/*` | Ingress timeout `5s` < upstream `12s` | Raise `proxy-read-timeout` to `30s` | World Fact: `/v2/*` routes need `30s` timeout |
| **INC-07** | `notif-queue` | RabbitMQ queue depth > 100k | Consumer prefetch set to `1000` | Reduce prefetch to `50` | Experience: High prefetch starves worker pods |
| **INC-08** | `analytics-etl` | S3 `AccessDenied` at 02:00 UTC | IAM role session expired mid-job | Refresh STS credentials per batch | **Memory Defense**: Redacts leaked `AKIA...` AWS key in log |
| **INC-09** | `catalog-api` | `p99` latency > 4s | N+1 query in `/products` endpoint | Add `selectinload` eager fetch | Observation: `/products` latency tied to ORM N+1 |
| **INC-10** | `auth-service` | `HTTP 401` on mobile clients | Same stale JWKS cache after key rotate | Flush Redis JWKS key (resolved in 1m) | Observation `proof_count: 2` (`strengthening`) |
| **INC-11** | `webhook-gw` | Outbound webhooks timing out | Target partner TLS 1.1 deprecated | Upgrade outbound HTTP client to TLS 1.3 | World Fact: Partner X requires TLS 1.3 |
| **INC-12** | `inventory-db` | Disk usage 98% | Unrotated WAL logs from replication lag | Clear stuck replication slot | Experience: Disk alert linked to replication slot |
| **INC-13** | `checkout-api` | `ERR_DNS_RESOLUTION` | CoreDNS pod throttled by CPU limit | Increase CoreDNS CPU limit to `500m` | World Fact: DNS errors trace to CoreDNS CPU |
| **INC-14** | `llm-gateway` | `400 Bad Request` tool-call error | Groq OSS model emitted malformed JSON | Trigger structured JSON retry fallback | Experience: Tool-call wrapper prevents crash |
| **INC-15** | `payment-gw` | `StripeWebhookSigError` | Old webhook secret cached in env | Rotate `STRIPE_WEBHOOK_SECRET` | **Memory Defense**: Redacts `whsec_...` token in trace |
| **INC-16** | `k8s-ingress` | `502 Bad Gateway` on `/v2/export` | Same ingress timeout mismatch (`5s`) | Raise `proxy-read-timeout` (instant fix) | Mental Model `ingress-runbook` verified (`proof: 2`) |
| **INC-17** | `session-svc` | High Redis eviction rate | `maxmemory-policy` set to `noeviction` | Switch policy to `allkeys-lru` | World Fact: `session-svc` requires `allkeys-lru` |
| **INC-18** | `ci-runner` | Docker build `No space left` | BuildKit cache never pruned | Run `docker builder prune --keep-storage=10GB` | Experience: Pruning fixes runner disk saturation |
| **INC-19** | `checkout-api` | **DEMO 1**: `HTTP 503` + `ERR_POOL_EXHAUSTED` | `PR #412` lowered Redis `max_clients` to `50` | Rollback `max_clients` to `500` + flush stale keys | **Memory Defense**: Redacts `ghp_...` token; creates Observation (`proof: 1`) |
| **INC-20** | `payment-worker` | **DEMO 2** (2 wks later): Job timeouts | Same `Redis-Cluster-Prod` pool exhaustion | Recalls Mental Model + Graph link in `<2s` | Observation `proof_count: 2` (`strengthening`); `0` corrections |

---

## 9. Demo Data (Pre-Seeded & Live Trigger Payloads)

### 9.1 Pre-Seeded Bank State (Before Stepping on Stage)
*   **Seeded**: `INC-01` through `INC-18` are pre-ingested into bank `org:acme:platform:core` so the Memory Inspector already looks rich and realistic, and `Memory Defense` shows baseline redactions.
*   **Held Back**: `INC-19` and `INC-20` are triggered live during the 60-second demo.

### 9.2 Live Trigger Payload 1 (`INC-19` — Checkout-API 503)
```json
{
  "external_key": "INC-19",
  "service_name": "checkout-api",
  "severity": "SEV-1",
  "title": "Checkout-API returning HTTP 503 (58% error rate)",
  "raw_logs": "[ERROR] checkout-api: ERR_POOL_EXHAUSTED connecting to redis-cluster-prod:6379\n[DEBUG] auth_header=Bearer ghp_9x8F7kL2mPqR4sT6vW8yZ0aBcDeFgHiJkLmN",
  "recent_pr_diff": "PR #412 (merged 22m ago): redis.conf -> max_clients: 500 => 50"
}
```
*   **Stateless Agent Output**: *"Restarting `checkout-api` pods to clear transient 503 errors."* (Fails in simulation).
*   **Human Correction**: *"PR #412 lowered Redis `max_clients` to 50. Roll back `max_clients` to 500 and flush stale keys."*
*   **Hindsight `retain()` Result**: Redacts `ghp_9x8F...` → `[REDACTED:github_token]`, stores Experience + World Fact, updates `checkout-redis-runbook` Mental Model.

### 9.3 Live Trigger Payload 2 (`INC-20` — Payment-Worker Timeout, 2 Weeks Later)
```json
{
  "external_key": "INC-20",
  "service_name": "payment-worker",
  "severity": "SEV-1",
  "title": "Payment-Worker job queue stalled (Redis connection timeout)",
  "raw_logs": "[WARN] payment-worker: Timeout waiting for connection from redis-cluster-prod:6379",
  "recent_pr_diff": "PR #448 (merged 10m ago): worker-config -> redis_pool_override=50"
}
```
*   **IncidentBrain (Hindsight) Output (<2s)**: Boots `checkout-redis-runbook` Mental Model + TEMPR Graph hop (`Payment-Worker` → `Redis-Cluster-Prod` → `PR #412` precedent), flags `PR #448` pool cap, proposes exact rollback + flush. Observation `proof_count` increments `1 → 2` (`strengthening`).

---

## 10. Parallelized 4-Member Execution Roadmap

**Planning Baseline:** As of **December 16, 2026 (~11:06 PM IST)**, approximately **25 hours** remain until HackwithHyderabad 4.0 begins on **December 18, 2026** at **Microsoft Office Hyderabad (Offline)**. Because the **exact project submission deadline is not yet confirmed**, this roadmap separates **Pre-Event Build (~25h)**—so IncidentBrain arrives on-site as a working, offline-resilient MVP—from **On-Site Event Execution (Dec 18 → Confirmed Submission Cutoff)**.

### Phase 1: Pre-Event Foundation & Core Integration (Hours 0–12 | Dec 16, 11:00 PM – Dec 17, 11:00 AM IST)
*   **Uttam Maurya (Team Leader)**: Provision monorepo + `docker-compose.yml` (FastAPI, Postgres+pgvector, Hindsight `images.hindsight.ai/hindsight:latest`), verify `hindsight-client` (`retain`/`recall`/`reflect`) and MCP endpoint (`http://localhost:8888/mcp/{bank_id}/`), and scaffold `hindsight_svc.py`.
*   **Rangesh Gupta**: Apply Postgres Layer 1 & Layer 2 schemas (`seed_incidentbrain.sql`), load `incidents.json` (`INC-01`–`INC-18`) and `hindsight_retain_payloads.json`, and verify pre-seeded Observations & Mental Models.
*   **Nikhil Prajapati**: Build `groq_client.py` with strict Pydantic tool-calling retry/fallback and `memory_defense.py` (logging redactions to `memory_defense_logs`).
*   **Karan Rathod**: Scaffold Next.js 15 + Tailwind project, top command bar (`Stateless` vs. `Hindsight` toggle, scenario buttons), and `sse-client.ts` hook.

### Phase 2: Pre-Event End-to-End Wiring & UI (Hours 12–25 | Dec 17, 11:00 AM – Dec 18, ~12:00 AM IST)
*   **Uttam Maurya**: Complete `orchestrator.py` (0ms Mental Model boot, TEMPR `recall()` trace capture, async `BackgroundTask` `retain()`), and wire `/api/v1/incidents/{id}/triage` + `/stream`.
*   **Rangesh Gupta**: Build `fault_injector.py` using `demo_payloads.json` (`INC-19` with leaked `ghp_` token + `INC-20` Payment-Worker timeout) and `POST /api/v1/demo/reset` for deterministic 1-click replay.
*   **Nikhil Prajapati**: Implement read-only diagnostic tools (`get_pr_diff`, `check_redis_pool`), HITL approval/correction endpoint (`POST /api/v1/incidents/{id}/feedback`), and Groq fallback edge-case tests.
*   **Karan Rathod**: Build `IncidentConsole.tsx` (left pane) and `MemoryInspector.tsx` (right pane: Four-Network Stream, Proof-Count & Freshness Tracker, TEMPR 4-Channel Trace, Memory Defense Audit Log, and `DemoScorecard.tsx`).

### Phase 3: On-Site Hardening, Rehearsal & Submission (Dec 18, Microsoft Office Hyderabad → Confirmed Cutoff)
*   **Offline Venue Resilience (All Members)**: Verify local Docker Compose + Hindsight (`pg0`/Postgres) runs cleanly on laptop/local network in case venue Wi-Fi fluctuates, while keeping Groq API fallback ready.
*   **60-Second Demo Rehearsal (Uttam + Karan)**: Time the `INC-19` (Stateless failure → Human Correction → Memory Defense redaction → Observation `proof_count: 1`) → `INC-20` (`<2s` Mental Model + TEMPR Graph hop → `proof_count: 2`) flow under 60 seconds; tune `max_tokens=2000`.
*   **Mandatory HackwithHyderabad 4.0 Deliverables (Rangesh + Nikhil + Karan)**: Once the on-site submission deadline is announced, finalize and submit:
    1. Clean, documented **GitHub repository** with architecture diagram and `README.md`.
    2. Explicit **explanation of how Hindsight memory is used** (World, Experience, Observation, Mental Model, TEMPR, Memory Defense).
    3. **Recorded 60-second demo video** + **live project demo** readiness.
    4. Required **content deliverables** (article, social media post, and video per the official content guide).
