# IncidentBrain — Self-Learning AI SRE Agent with Hindsight

**IncidentBrain** is a deterministic, self-learning AI Incident Response & SRE Triage war room built for **HackwithHyderabad 4.0** (*"AI Agents That Learn Using Hindsight"*). It eliminates institutional outage amnesia by pairing **Hindsight** 4-network biomimetic memory (`World`, `Experience`, `Observation`, `Mental Model`), a 6-state finite state machine, two-pass **Memory Defense**, PostgreSQL 16 + `pgvector` persistence, Band AI Desktop multi-agent routing, and a **₹0 / \$0.00** free-tier LLM cascade (**Groq** + **Gemini** fallback).

![IncidentBrain Split-Screen UI](docs/incidentbrain_ui_snapshot.png)

> **Full 5-Beat Live Demo Recording:** [docs/incidentbrain_full_demo.webm](docs/incidentbrain_full_demo.webm)  
> **Engineering Write-Up:** [article.md](article.md)  
> **Hackathon Submission Pack & 60s Script:** [docs/SUBMISSION_PACK.md](docs/SUBMISSION_PACK.md)  
> **Band AI Desktop + Hindsight MCP Guide:** [docs/BAND_AI_SETUP.md](docs/BAND_AI_SETUP.md)

---

## Architecture & Key Capabilities

![IncidentBrain Architecture](docs/screenshots/00-architecture-diagram-hq.png)

1. **6-State Deterministic Lifecycle**
   - `INGESTED_AND_SCRUBBED` → `TRIAGING` → `INVESTIGATING` → `AWAITING_HITL` → `EXECUTED_AND_VERIFIED` → `CONSOLIDATING` → `RESOLVED` (with explicit `FAILED_REMEDIATION` guard).
2. **Dual-Scope Hindsight Memory + Live `pgvector` Isolation**
   - Service banks (`org:{org_id}:service:{svc}`) + shared platform bank (`org:{org_id}:platform:core`), isolated in PostgreSQL schema `hindsight` (`HINDSIGHT_API_DATABASE_SCHEMA=hindsight`).
   - Pre-seeded baseline (`INC-01`–`INC-18`) + live cross-service knowledge transfer (`INC-19` `checkout-api` → `INC-20` `payment-worker` in `<2s` via `hindsight-mental-model (0ms)`).
   - TEMPR 4-channel retrieval (Semantic, BM25, Graph, Temporal) with temporal superseding (`valid_from`, `valid_to`, `superseded_by`) and `300ms` State 6 consolidation barrier.
3. **Two-Pass Memory Defense & Multi-Tenant `X-Org-ID` Guard**
   - Redacts GitHub PATs (`ghp_`), AWS Keys (`AKIA`), Stripe secrets (`whsec_`), Bearer JWTs, DB URIs, PII (`EMAIL_PII`, `PHONE_PII`), and blocks OWASP ASI06 prompt injections before LLM or Hindsight `retain()`, logging SHA-256 hashes to `memory_defense_logs` and sandboxing logs in `<untrusted_telemetry>`.
   - Enforces `X-Org-ID` multi-tenancy (`403 Forbidden` on cross-tenant bank traversal).
4. **Tiered Blast-Radius Guardrails & HITL**
   - Python Read-Only Allowlist prevents LLMs from self-declaring `TIER-0`: `TIER-0` (read-only), `TIER-1` (reversible config rollback — requires HITL), `TIER-2` (blocked/destructive).
5. **Zero-Cost LLM Cascade & Offline Resilience**
   - Cascade: `openai/gpt-oss-120b` → `qwen/qwen3.8-27b` → `openai/gpt-oss-20b` → `gemini-3.5-flash-lite` → `deterministic-offline-guard` (100% offline-resilient if venue Wi-Fi drops).
6. **Band AI Desktop Bridge & Hindsight MCP**
   - `BandDesktopBridge` (`backend/app/agent/band_client.py`) publishes `#war-room-{id}` handoffs to Band AI Desktop (`:7777`) with automatic local mesh fallback, alongside Hindsight MCP at `http://localhost:8888/mcp/org:acme-fintech:platform:core/`.

---

## Repository Structure

```text
incident-brain/
├── backend/
│   ├── app/
│   │   ├── agent/          # Orchestrator, BandDesktopBridge, Groq/Gemini router, Memory Defense, tools
│   │   ├── api/            # FastAPI REST & SSE endpoints (incidents, memory, demo, X-Org-ID deps)
│   │   ├── data/           # Fault injector & seed manifest loader
│   │   ├── db/             # PostgreSQL 16 + pgvector schema (init.sql, models, Layer 2 repo)
│   │   └── memory/         # Hindsight 4-network service & Pydantic schemas
│   ├── seeds/              # Pydantic generator (generate_seeds.py) + 8 structured seed artifacts
│   ├── tests/              # Pytest unit, security, tenant, offline & lifecycle tests (15 tests)
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/               # Next.js 15 + Tailwind CSS Split-Screen Incident Console & Memory Inspector
├── docs/                   # Demo video (.webm), UI snapshot (.png), screenshots/, Band AI MCP config & Submission Pack
├── article.md              # Engineering write-up on Hindsight 4-network memory & TEMPR cross-service triage
├── docker-compose.yml      # Postgres (pgvector + auto-seed), Hindsight server, Backend, Frontend
└── .env.example
```

---

## Data Sources & `backend/seeds/`

Incident scenarios (`INC-01`–`INC-20` + `INC-ADV-01` adversarial fixture) are grounded in:
- **Loghub (`logpai/loghub`)** — `OpenStack` and `HDFS` log templates & traces
- **Public SRE Postmortems (`danluu/post-mortems`)** — Real-world outage patterns
- **Pydantic Seed Generator** — [backend/seeds/generate_seeds.py](backend/seeds/generate_seeds.py)

To download the raw reference datasets locally into `data_sources/` (git-ignored):

```powershell
mkdir data_sources -Force
cd data_sources
git clone --depth 1 https://github.com/danluu/post-mortems.git
git clone --filter=blob:none --sparse https://github.com/logpai/loghub.git
cd loghub
git sparse-checkout set OpenStack HDFS
```

### Seed Artifacts (`backend/seeds/`)
- `incidents.json` (`INC-01`–`INC-18` pre-seeded + `INC-19`/`INC-20` live templates + `INC-ADV-01` fixture)
- `world_facts.json`, `experiences.json`, `observations.json`, `mental_models.json`
- `hindsight_retain_payloads.json`, `demo_payloads.json`, `seed_incidentbrain.sql`

---

## Quick Start

### 1. Environment Setup
Copy `.env.example` to `.env` and set your `GROQ_API_KEY` (and optional `GEMINI_API_KEY` / `GEMINI_API_KEYS`).

### 2. Option A — Full Stack with Docker Compose
```powershell
docker compose up -d --build
```

### 3. Option B — Run Backend & Frontend Locally
Start PostgreSQL + Hindsight in Docker:
```powershell
docker compose up -d postgres hindsight
```

Run the backend (`uv`):
```powershell
cd backend
uv sync
uv run pytest -v
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run the frontend (`npm`):
```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** in your browser (`http://localhost:8000/docs` for Swagger API, `http://localhost:8888/health` for Hindsight).

---

## Key API Routes (`X-Org-ID` Multi-Tenant Header)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/incidents` | Ingest incident (`INC-19` / `INC-20`) & run Memory Defense |
| `POST` | `/api/v1/incidents/{id}/triage` | Run 6-state triage & propose blast-radius classified remediation |
| `GET` | `/api/v1/incidents/{id}/stream` | Contract C live SSE stream (`security.redacted` → `memory.consolidated`) |
| `POST` | `/api/v1/incidents/{id}/feedback` | Submit HITL approval/correction & consolidate Hindsight memory |
| `GET` | `/api/v1/memory/{bank_id}/inspector` | Fetch 4-network Memory Inspector & Defense logs (`403` cross-tenant) |
| `POST` | `/api/v1/memory/{bank_id}/recall-trace` | Execute TEMPR 4-channel retrieval breakdown |
| `GET` | `/api/v1/demo/seeds` | Inspect `backend/seeds/` manifest, counts & provenance |
| `POST` | `/api/v1/demo/seeds/reload` | Reload baseline seeds & sync to live Hindsight |
| `POST` | `/api/v1/demo/reset` | Reset demo (`<0.3s`) to clean `INC-01`–`INC-18` baseline |
| `GET` | `/api/v1/telemetry/quota` | Live Groq/Gemini free-tier quota telemetry |

---

## Verification Status (Gates 7A–7C)
- **Backend (`uv run pytest -v`):** `15 passed` (Memory Defense secrets/PII/injection, Python allowlist, JSON repair, `INC-19 → INC-20` learning loop, 8 seed artifacts, temporal superseding, `X-Org-ID` `403`, `FAILED_REMEDIATION`, offline resilience, repo-root `.env` resolution, Groq cascade contract, Gemini multi-key `429` failover/cooldown, and Band Desktop Contract B bridge).
- **Frontend (`npm run build`):** Production Next.js 15 build & TypeScript check passed (`0` errors).
- **Timed 60s Demo Rehearsal (`Gate 7C`):** Complete 5-beat flow elapsed in `5.31s` (`Reset: 0.29s`, `INC-20` cross-service transfer: `1.24s` with `0` human corrections, `proof_count: 1 → 2`).

---

## Contributors
| Name | Email | Focus Area |
|---|---|---|
| **Uttam Maurya** | `uttammaurya7167@gmail.com` | Hindsight Orchestrator, Multi-Agent Coordination, Consolidation Barrier |
| **Rangesh Gupta** | `rangeshsha@gmail.com` | PostgreSQL 16 + `pgvector` Schema, Loghub/SRE Seed Data, Fault Injection |
| **Nikhil Prajapati** | `prajapatinikhil598@gmail.com` | Groq/Gemini Multi-LLM Router, JSON Repair, Two-Pass Memory Defense |
| **Karan Rathod** | — | Next.js 15 Frontend, Memory Inspector, TEMPR Trace & Demo Scorecard |
