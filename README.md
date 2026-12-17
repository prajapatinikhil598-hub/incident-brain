<p align="center">
  <img src="docs/incidentbrain_logo.jpg" alt="IncidentBrain Logo" width="220" />
</p>

# IncidentBrain — Self-Learning AI SRE Agent with Hindsight

[![CI](https://github.com/prajapatinikhil598-hub/incident-brain/actions/workflows/ci.yml/badge.svg)](https://github.com/prajapatinikhil598-hub/incident-brain/actions/workflows/ci.yml)
[![CodeQL](https://github.com/prajapatinikhil598-hub/incident-brain/actions/workflows/codeql.yml/badge.svg)](https://github.com/prajapatinikhil598-hub/incident-brain/actions/workflows/codeql.yml)

**IncidentBrain** is a deterministic, self-learning AI Incident Response & SRE Triage war room built for **HackwithHyderabad 4.0** (*"AI Agents That Learn Using Hindsight"*). It eliminates institutional outage amnesia by pairing **Hindsight** 4-network biomimetic memory (`World`, `Experience`, `Observation`, `Mental Model`), a 6-state finite state machine, two-pass **Memory Defense**, PostgreSQL 16 + `pgvector` persistence, Band AI Desktop multi-agent routing, and a **₹0 / \$0.00** free-tier LLM cascade (**Groq** + **Gemini** fallback).

![IncidentBrain Split-Screen UI](docs/incidentbrain_ui_snapshot.png)

> **Watch Demo Video (Google Drive):** [IncidentBrain Live Demo & Walkthrough](https://drive.google.com/file/d/1KECMof5Mg7Z5np1R4h1h9e4oegnUvN52/view?usp=sharing)  
> **120s Captioned Presentation Video (Local):** [docs/incidentbrain_presentation_120s.mp4](docs/incidentbrain_presentation_120s.mp4)  
> **Full 5-Beat Live Demo Recording (Local):** [docs/incidentbrain_full_demo.webm](docs/incidentbrain_full_demo.webm)  
> **Engineering Write-Up:** [article.md](article.md)  
> **Hackathon Submission Pack & 60s Script:** [docs/SUBMISSION_PACK.md](docs/SUBMISSION_PACK.md)  
> **Band AI Desktop Setup & Beginner 16:9 Walkthrough:** [docs/BAND_AI_SETUP.md](docs/BAND_AI_SETUP.md) · [docs/BAND_AI_WALKTHROUGH.md](docs/BAND_AI_WALKTHROUGH.md)  
> **20-Incident Evaluation Harness Manual:** [docs/EVALUATION_HARNESS_MANUAL.md](docs/EVALUATION_HARNESS_MANUAL.md)

---

## Architecture & Key Capabilities

![IncidentBrain Architecture](docs/screenshots/00-architecture-diagram-hq.png)

1. **6-State Deterministic Lifecycle**
   - `INGESTED_AND_SCRUBBED` → `TRIAGING` → `INVESTIGATING` → `AWAITING_HITL` → `EXECUTED_AND_VERIFIED` → `CONSOLIDATING` → `RESOLVED` (with explicit `FAILED_REMEDIATION` guard).
2. **Dual-Scope Hindsight Memory + Live `pgvector` Isolation**
   - Service banks (`org:{org_id}:service:{svc}`) + shared platform bank (`org:{org_id}:platform:core`), isolated in PostgreSQL schema `hindsight` (`HINDSIGHT_API_DATABASE_SCHEMA=hindsight`).
   - Pre-seeded baseline (`INC-01`–`INC-18`) + live cross-service knowledge transfer (`INC-19` `checkout-api` → `INC-20` `payment-worker` in `<2s` via `hindsight-mental-model (0ms)`).
   - TEMPR 4-channel retrieval (Semantic, BM25, Graph, Temporal) with temporal superseding (`valid_from`, `valid_to`, `superseded_by`) and `300ms` State 6 consolidation barrier.
3. **Two-Pass Memory Defense, `X-Org-ID` & Native PostgreSQL RLS**
   - Redacts GitHub PATs (`ghp_`), AWS Keys (`AKIA`), Stripe secrets (`whsec_`), Bearer JWTs, DB URIs, PII (`EMAIL_PII`, `PHONE_PII`), and blocks OWASP ASI06 prompt injections before LLM or Hindsight `retain()`, logging SHA-256 hashes to `memory_defense_logs` and sandboxing logs in `<untrusted_telemetry>`.
   - Enforces `X-Org-ID` API scoping (`403 Forbidden` cross-tenant) AND native PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` via non-superuser role `incidentbrain_app` + `SET LOCAL app.current_org_id`).
4. **Tiered Blast-Radius Guardrails & HITL**
   - Python Read-Only Allowlist prevents LLMs from self-declaring `TIER-0`: `TIER-0` (read-only), `TIER-1` (reversible config rollback — requires HITL), `TIER-2` (blocked/destructive).
5. **Production Live Webhooks, Loghub BGL Replay & 20-Incident Eval Harness**
   - Live ingestion webhooks (`/api/v1/webhooks/{pagerduty,alertmanager,github}`), `DiagnosticAdapter` (`LiveConnectorAdapter` for GitHub PR API + `kubectl`, vs `OfflineFaultInjectorAdapter`), and live Loghub `BGL`/`OpenStack`/`HDFS` streaming replay (`/api/v1/incidents/replay-loghub`).
   - Automated comparative evaluation harness across `INC-01`–`INC-20` + `INC-ADV-01` (`backend/app/eval/evaluate_harness.py` & `GET /api/v1/eval/benchmark`).
6. **Zero-Cost LLM Cascade & Hindsight `reflect()` Integration**
   - Configures Hindsight bank disposition traits (`disposition_skepticism=4`, `disposition_literalism=4`, `disposition_empathy=2`) via `PUT /v1/default/banks/{bank_id}` and supports live `POST /reflect`.
   - Cascade: `openai/gpt-oss-120b` → `qwen/qwen3.8-27b` → `openai/gpt-oss-20b` → `gemini-3.5-flash-lite` → `deterministic-offline-guard`.
7. **Band AI Desktop Bridge & Hindsight MCP**
   - `BandDesktopBridge` ([backend/app/agent/band_client.py](backend/app/agent/band_client.py)) publishes live `TriageScout -> CodebaseForensics -> RunbookCommander` handoff traces to Band Desktop (`IncidentBrain War Room`) with automatic local simulator fallback and non-cascading formatting so UI runs don't trigger redundant agent turns.
   - Live `@mention` queries inside Band Desktop connect to `hindsight-platform-core` via [hindsight_mcp_stdio.py](backend/app/memory/hindsight_mcp_stdio.py), which compacts `recall` payloads to the top 5 matches to keep free-tier token usage minimal, alongside optional multi-key routing via [scripts/gemini_key2.cmd](scripts/gemini_key2.cmd).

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
├── scripts/                # Windows War Room & conflict-free full-stack PowerShell/CMD launchers
├── .github/                # CI, CodeQL, Dependabot, issue templates & PR template
├── docs/                   # Demo video (.webm), UI snapshot (.png), screenshots/, Band AI guides & Submission Pack
├── CONTRIBUTING.md         # Local setup, commit guidelines & PR checklist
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
Copy `.env.example` to `.env` and set your `GROQ_API_KEY` (and `GEMINI_API_KEY` / `GEMINI_API_KEY_2` for fallback & Band Desktop War Room agents).

### 2. Option A — Full Stack with Docker Compose
```powershell
docker compose up -d --build
```
*(Note: `docker-compose.yml` sets `BAND_CLI_LIVE_DISPATCH=false` inside the Linux container because Band Desktop runs on the Windows host. Use Option B or C for live Band Desktop dispatch.)*

### 3. Option B — Run Backend & Frontend Locally (Windows Host)
Start PostgreSQL + Hindsight in Docker:
```powershell
docker compose up -d postgres hindsight
```

Run the backend (`uv`):
```powershell
cd backend
uv sync --extra dev
uv run --extra dev python -m pytest -v
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run the frontend (`npm`):
```powershell
cd frontend
npm install
npm run dev
```

### 4. Option C — One-Command Stack + Band AI Desktop War Room (Windows)
To clear any stale listeners on ports `8000`/`3000`, recreate `hindsight` with `.env` keys, start Backend + Frontend, and restart the Band daemon with fresh credentials:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_all.ps1
```
Or launch only Band Desktop + daemon (`band preflight`):
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_band_war_room.ps1
```

Open **`http://localhost:3000`** in your browser (`http://localhost:8000/docs` for Swagger API, `http://localhost:8888/health` for Hindsight) and snap it side-by-side with **Band Desktop** (`IncidentBrain War Room`). See [docs/BAND_AI_WALKTHROUGH.md](docs/BAND_AI_WALKTHROUGH.md) for the step-by-step stage guide.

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
| `POST` | `/api/v1/memory/{bank_id}/reflect` | Invoke live Hindsight `/reflect` synthesis with disposition traits |
| `GET` | `/api/v1/memory/{bank_id}/profile` | Sync/inspect Hindsight bank disposition profile |
| `POST` | `/api/v1/webhooks/{pagerduty,alertmanager,github}` | Live alert & PR regression webhook ingestion |
| `POST` | `/api/v1/incidents/replay-loghub` | Stream real anomalous windows from `Loghub` (`BGL`, `OpenStack`, `HDFS`) |
| `GET` | `/api/v1/connectors/status` | Inspect `LiveConnectorAdapter` (`kubectl`, GitHub PR API) & Loghub sources |
| `GET` | `/api/v1/eval/benchmark` | Run comparative 20-incident (`INC-01`–`INC-20`) Stateless vs. Hindsight benchmark |
| `GET` | `/api/v1/demo/seeds` | Inspect `backend/seeds/` manifest, counts & provenance |
| `POST` | `/api/v1/demo/seeds/reload` | Reload baseline seeds & sync to live Hindsight |
| `POST` | `/api/v1/demo/reset` | Reset demo (`<0.3s`) to clean `INC-01`–`INC-18` baseline |
| `GET` | `/api/v1/telemetry/quota` | Live Groq/Gemini free-tier quota telemetry |

---

## Band.ai Desktop War Room — Live 16:9 Multi-Agent Output

Live side-by-side execution of **Band.ai Desktop** (`@TriageScout`, `@CodebaseForensics`, `@RunbookCommander` via `hindsight-platform-core` MCP) synchronized with the **IncidentBrain Control Plane** (`INC-19` → `INC-20`):

![Band AI War Room Live Agents & IncidentBrain Control Plane](docs/screenshots/05-band-war-room-live-agents.jpg)

![Band AI War Room Handoffs & Memory Consolidation](docs/screenshots/06-band-war-room-inc20-split.jpg)

---

## AI Reliability, Grounding, Memory & Evaluation

- **Reliable AI Responses:** Strict Pydantic output contracts (`TriageDecisionSchema`), request validation (`CreateIncidentRequest`), JSON extraction/repair, explicit `20s` timeouts + bounded retries, cooldown-aware Groq → Gemini multi-key failover, deterministic offline synthesis fallback, and live token/quota telemetry (`/api/v1/telemetry/quota`).
- **Grounded Recommendations:** Every proposal separates **evidence** (`evidence.supporting_logs`, `supporting_pr_diff`, `supporting_memories`) from the generated **hypothesis** (`diagnosis_status: "hypothesis_awaiting_verification"`, `is_verified_root_cause: false`) with explicit `confidence` and `uncertainty_note` until human HITL execution marks it `verified_root_cause`.
- **Incident Memory Governance:** Content-hashed deduplication in `retain_and_consolidate()` prevents duplicate experience records (strengthening `proof_count` instead), TEMPR 4-channel retrieval + Mental Models track outcomes, and temporal superseding (`valid_from`, `valid_to`, `superseded_by`) retires stale config facts.

### 20-Incident Evaluation Benchmark (`python -m app.eval.evaluate_harness --summary-only`)

| Metric | Stateless Baseline | IncidentBrain (Hindsight) |
|---|---:|---:|
| **Diagnosis Accuracy** | `0.0%` | **`85.0%`** (`+85.0%`) |
| **Retrieval Relevance** | `0.0%` | **`95.0%`** |
| **Unsupported Claims Rate** | `100.0%` | **`0.0%`** |
| **Remediation Safety (Allowlist + HITL)** | `0.0%` | **`100.0%`** |
| **Failure Recovery Rate** | `100.0%` | **`100.0%`** |
| **Mean Triage Latency** | `98.8 ms` | `1796.7 ms` (`<2s` on `INC-20`) |
| **Estimated Cost / Analysis** | `$0.00` | **`$0.00`** |
| **Memory Defense Catch Rate (`INC-ADV-01`)** | `100.0%` | **`100.0%`** |

---

## Verification Status (Gates 7A–7C + Extended Enterprise Hardening)
- **Backend (`uv run --extra dev python -m pytest -v`):** `80 passed, 0 failed, 0 skipped` (API validation, security & cross-tenant isolation, failure resilience, Memory Defense, Python allowlist, JSON repair, `INC-19 → INC-20` loop, grounded evidence & memory dedup, temporal superseding, Native PostgreSQL RLS, Hindsight profile & `/reflect`, live webhooks + Loghub BGL replay, 20-incident comparative AI evaluation harness, Groq cascade, Gemini multi-key cooldown, Band Desktop bridge).
- **Frontend (`npx tsc --noEmit && npm run build`):** TypeScript check and Next.js 15 production build pass cleanly.
- **Docker Full-Stack (`docker compose build backend frontend`):** Both `incidentbrain-backend:latest` and production Next.js 15 `incidentbrain-frontend:latest` (`npm run build && npm run start`) built cleanly.

---

## Contributors
| Name | Email | Focus Area |
|---|---|---|
| **Uttam Maurya** | `uttammaurya7167@gmail.com` | Hindsight Orchestrator, Multi-Agent Coordination, Consolidation Barrier |
| **Rangesh Gupta** | `rangeshsha@gmail.com` | PostgreSQL 16 + `pgvector` Schema, Loghub/SRE Seed Data, Fault Injection |
| **Nikhil Prajapati** | `prajapatinikhil598@gmail.com` | Groq/Gemini Multi-LLM Router, JSON Repair, Two-Pass Memory Defense |
| **Karan Rathod** | `karanrathod1707@gmail.com` | Next.js 15 Frontend, Memory Inspector, TEMPR Trace & Demo Scorecard |

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, commit conventions, and pull request guidelines.
