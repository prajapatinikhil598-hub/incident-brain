# IncidentBrain — Self-Learning AI SRE Agent with Hindsight

**IncidentBrain** is a deterministic, self-learning AI Incident Response & SRE Triage system built for **HackwithHyderabad 4.0** (*"AI Agents That Learn Using Hindsight"*). It combines a 6-state finite state machine, dual-scope **Hindsight** 4-network memory (`world`, `experience`, `observation`, `mental_model`), two-pass **Memory Defense** (secret & prompt-injection redaction), and a tiered free-tier LLM cascade (**Groq** + **Gemini** fallback).

---

## Architecture & Key Capabilities

1. **6-State Deterministic Lifecycle**
   - `INGESTED_AND_SCRUBBED` → `TRIAGING` → `INVESTIGATING` → `AWAITING_HITL` → `EXECUTED_AND_VERIFIED` → `CONSOLIDATING` → `RESOLVED`
2. **Dual-Scope Hindsight Memory (`org:{org_id}:service:{svc}` & `org:{org_id}:platform:core`)**
   - Pre-seeded baseline (`INC-01`–`INC-18`) + live cross-service knowledge transfer (`INC-19` Checkout-API → `INC-20` Payment-Worker).
   - TEMPR 4-channel retrieval (Semantic, BM25, Graph, Temporal).
3. **Two-Pass Memory Defense**
   - Redacts GitHub PATs, AWS Access Keys, Stripe Webhook Secrets, Bearer tokens, and blocks prompt injections before any telemetry touches LLM prompts or vector memory.
4. **Tiered Blast-Radius Guardrails & HITL**
   - `TIER-0` (read-only), `TIER-1` (config rollback — requires HITL approval), `TIER-2` (blocked/destructive).
5. **Free-Tier LLM & Quota Telemetry**
   - Cascade: `openai/gpt-oss-120b` → `qwen/qwen3-32b` → `llama-3.3-70b-versatile` → `llama-3.1-8b-instant` → `gemini-2.5-flash`.

---

## Repository Structure

```text
incident-brain/
├── backend/
│   ├── app/
│   │   ├── agent/          # Orchestrator, Groq/Gemini router, Memory Defense, tools
│   │   ├── api/            # FastAPI REST & SSE endpoints (incidents, memory, demo)
│   │   ├── data/           # Fault injector & seed manifest loader
│   │   ├── db/             # PostgreSQL 16 + pgvector schema (init.sql, models)
│   │   └── memory/         # Hindsight 4-network service & Pydantic schemas
│   ├── seeds/              # 8 pre-structured seed files (Loghub + post-mortems)
│   ├── tests/              # Pytest unit & lifecycle tests
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/               # Next.js 15 + Tailwind CSS Incident Console & Memory Inspector
├── docker-compose.yml      # Postgres (pgvector), Hindsight server, Backend, Frontend
└── .env.example
```

---

## Data Sources & `backend/seeds/`

Failure patterns and log signatures in `backend/seeds/` are grounded in:
- **Loghub (`logpai/loghub`)** — `OpenStack` and `HDFS` log templates & traces
- **Public SRE Postmortems (`danluu/post-mortems`)** — Real-world outage patterns

To download the raw reference datasets locally into `data_sources/` (git-ignored):

```powershell
mkdir data_sources -Force
cd data_sources
git clone --depth 1 https://github.com/danluu/post-mortems.git
git clone --filter=blob:none --sparse https://github.com/logpai/loghub.git
cd loghub
git sparse-checkout set OpenStack HDFS
```

### Seed Files (`backend/seeds/`)
- `incidents.json` (`INC-01`–`INC-18` pre-seeded + `INC-19`/`INC-20` templates)
- `world_facts.json`, `experiences.json`, `observations.json`, `mental_models.json`
- `hindsight_retain_payloads.json`, `demo_payloads.json`, `seed_incidentbrain.sql`

---

## Quick Start

### 1. Environment Setup
Copy `.env.example` to `.env` and add your API keys (`GROQ_API_KEY`, optional `GEMINI_API_KEY`).

### 2. Run Backend Locally (`uv`)
```powershell
cd backend
uv sync
uv run pytest -v
uv run uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend Locally (`npm`)
```powershell
cd frontend
npm install
npm run dev
```

### 4. Or Run Full Stack with Docker
```powershell
docker compose up --build
```

---

## Key API Routes

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/incidents/ingest` | Ingest incident (`INC-19` / `INC-20`) & run Memory Defense |
| `POST` | `/api/v1/incidents/{id}/triage` | Run 6-state triage & propose remediation |
| `POST` | `/api/v1/incidents/{id}/feedback` | Submit HITL approval & consolidate Hindsight memory |
| `GET` | `/api/v1/demo/seeds` | Inspect `backend/seeds/` manifest, counts & provenance |
| `POST` | `/api/v1/demo/seeds/reload` | Reload baseline seed memories |
| `POST` | `/api/v1/demo/reset` | Reset demo to clean `INC-01`–`INC-18` baseline |
| `GET` | `/api/v1/telemetry/quota` | Live Groq/Gemini free-tier quota telemetry |

---

## Team
- **Uttam Maurya** (`uttammaurya7167@gmail.com`) — Hindsight Orchestrator, Multi-Agent Coordination, Consolidation Barrier
- **Rangesh Gupta** — PostgreSQL 16 + `pgvector` Schema, Loghub/SRE Seed Data, Fault Injection
- **Nikhil Prajapati** — Groq/Gemini Multi-LLM Router, JSON Repair, Two-Pass Memory Defense
- **Karan Rathod** — Next.js 15 Frontend, Memory Inspector, TEMPR Trace & Demo Scorecard
