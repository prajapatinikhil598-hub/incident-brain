# IncidentBrain — HackwithHyderabad 4.0 Submission & Venue Readiness Pack

**Event:** HackwithHyderabad 4.0 — *"AI Agents That Learn Using Hindsight"* (December 18, 2026 · Microsoft Office Hyderabad)  
**Repository:** `https://github.com/prajapatinikhil598-hub/incident-brain`  
**Team:** Uttam Maurya (Team Leader, `uttammaurya7167@gmail.com`), Rangesh Gupta, Nikhil Prajapati, Karan Rathod

---

## 1. Hindsight Memory Write-Up (Submission Summary)

### Problem Statement
Production SRE teams suffer from **institutional outage amnesia**: stateless AI bots repeat the same bad diagnostics across sessions, while naive vector RAG retrieves noisy log chunks without distinguishing verified fixes from failed hypotheses or outdated configurations.

### How IncidentBrain Solves This with Hindsight
1. **4-Network Biomimetic Memory (`World`, `Experience`, `Observation`, `Mental Model`)**
   - `World Facts`: Canonical system topology (`Redis-Cluster-Prod` shared by `Checkout-API` and `Payment-Worker`, `max_clients=500`) with temporal superseding (`valid_from`, `valid_to`, `superseded_by`).
   - `Experiences`: Episodic incident records (`INC-01`–`INC-18` + `FAILED_REMEDIATION` anti-patterns).
   - `Observations`: Consolidated causal patterns with live `proof_count` (`1 → 2`) and `freshness_trend` (`strengthening`).
   - `Mental Models`: Pre-computed standing runbooks (`mm-checkout-redis-runbook`) read in `0ms` without LLM latency.
2. **Dual-Scope Multi-Tenant Memory Banks + `X-Org-ID` Isolation**
   - Service bank (`org:acme-fintech:service:{service}`) + shared platform bank (`org:acme-fintech:platform:core`) enable cross-service transfer while blocking cross-tenant traversal with `403 Forbidden`.
3. **TEMPR 4-Channel Retrieval + 300ms Consolidation Barrier**
   - Combines Semantic, BM25, Graph (`Payment-Worker → Redis-Cluster-Prod → PR #412`), and Temporal scoring, and guards `INC-20` until State 6 `retain()` + `memory.consolidated` completes.
4. **Two-Pass Memory Defense & Deterministic Blast-Radius Guardrails**
   - Scrubs GitHub PATs (`ghp_`), AWS Keys (`AKIA`), Stripe secrets (`whsec_`), Bearer JWTs, DB URIs, PII (email/phone), and OWASP ASI06 prompt injections before any prompt or `retain()`, wrapping raw logs in `<untrusted_telemetry>`.
   - Python Read-Only Allowlist prevents LLMs from self-declaring `TIER-0` on mutating commands (`TIER-1` / `TIER-2` require HITL).

---

## 2. 60-Second Live Stage Demo Script (`Gate 7C`)

| Time | Beat | Action on 16:9 Split Screen | What Judges See |
|---|---|---|---|
| **0–5s** | **Reset** | Click **Reset Demo** | `POST /api/v1/demo/reset` restores `INC-01`–`INC-18` in `<2s`. |
| **5–15s** | **Stateless Failure** | Toggle **Stateless** → Click **Trigger INC-19** | Agent has zero PR/graph memory; proposes generic `restart_pod checkout-api`. |
| **15–30s** | **IncidentBrain Triage & Defense** | Toggle **Hindsight** → Click **Trigger INC-19** | `[REDACTED:GITHUB_PAT]` logged; `@TriageScout → @CodebaseForensics → @RunbookCommander` isolates `PR #412` (`max_clients: 500 => 50`). |
| **30–45s** | **HITL & Consolidation** | Click **Approve & Execute** (with note) | State 5 verifies fix; State 6 `300ms` barrier writes `obs-redis-pool` (`proof: 1`) + `mm-checkout-redis-runbook` and emits `memory.consolidated`. |
| **45–60s** | **Cross-Service Transfer** | Click **Trigger INC-20** → **Approve** | `0ms` Mental Model boot + TEMPR Graph hop (`Payment-Worker → Redis-Cluster-Prod → PR #412`) resolves in `<2s` with `0` corrections (`proof_count: 1 → 2`). |

---

## 3. On-Site Offline & Pre-Stage Checklist (`Gate 7D`)
- [ ] Docker Desktop running (`incidentbrain-postgres` & `incidentbrain-hindsight` both `(healthy)`).
- [ ] Local embeddings (`BAAI/bge-small-en-v1.5`) & reranker (`hs-rerank-1`) cached inside Hindsight container.
- [ ] FastAPI (`http://localhost:8000/docs`) and Next.js (`http://localhost:3000`) running.
- [ ] Optional: Add free Google AI Studio `GEMINI_API_KEY` in `.env` for Tier-5 multi-cloud fallback.
- [ ] Offline fallback verified: if venue Wi-Fi drops, `deterministic-offline-guard` + local Hindsight mirror + `BandDesktopBridge` fallback complete the 60s demo uninterrupted.
- [ ] Click **Reset Demo** 30 seconds before stepping on stage.
