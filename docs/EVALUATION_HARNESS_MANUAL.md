# IncidentBrain Automated 20-Incident Evaluation Harness — Engineering Manual

## 1. Root-Cause Diagnosis: Why All 20 Incidents Could Not Run Previously

When auditing the initial implementation against **v3 Section 6.4 (Automated Comparative Evaluation Harness)**, running `INC-01` through `INC-18` alongside `INC-19` and `INC-20` failed due to three specific architectural gaps:

1. **Restricted Data Loader (`backend/app/data/fault_injector.py`)**:
   - `load_demo_payload(external_key)` only read `demo_payloads.json`, which contains only live stage triggers (`INC-19`, `INC-20`, `INC-ADV-01`).
   - Passing `INC-01`–`INC-18` raised `KeyError: Unknown demo incident key`.
2. **Hardcoded Redis Runbook Shortcut (`backend/app/agent/orchestrator.py`)**:
   - Previously, `run_triage()` checked `any(m.id == "mm-checkout-redis-runbook" for m in mental_models)` without inspecting whether the incoming incident actually involved Redis or another subsystem (PostgreSQL locks, Kafka consumer lag, JWKS cache TTL, K8s ingress 502s, S3/AWS secret leaks).
   - As soon as `INC-19` consolidated `mm-checkout-redis-runbook`, every subsequent incident falsely matched the Redis fast path.
3. **Static Offline Guard Fallback (`orchestrator.py`)**:
   - When the Groq/Gemini cascade failed or ran offline, the fallback always emitted `"Shared Redis-Cluster-Prod pool exhaustion"` instead of synthesizing hypotheses from TEMPR recall hits, PR diffs, and sanitized telemetry.

---

## 2. Engineering Resolution (Zero Hardcoding)

1. **Unified Incident Loader (`fault_injector.py`)**:
   - `load_demo_payload(external_key)` now resolves live triggers (`demo_payloads.json`) and falls back transparently to `incidents.json` (`INC-01`–`INC-18`).
   - Added `load_all_eval_incidents()` merging `INC-01` through `INC-20` in chronological order.
2. **Relevance-Scored Dynamic Mental Model Matcher (`_match_relevant_mental_model` in `orchestrator.py`)**:
   - Tokenizes `(service_name + title + symptom_summary + sanitized_logs + recent_pr_diff)` and scores overlap against each Mental Model card, filtering out meta-policy cards (`mm-secret-redaction-policy`).
   - Ensures `"mm-checkout-redis-runbook"` activates ONLY on Redis / `max_clients` / `redis_pool_override` failures, preserving the `<2s` SLA for `INC-20` while allowing unrelated services (`order-router`, `inventory-svc`, `auth-gateway`) to take 2-hop TEMPR + PR forensics paths.
3. **Dynamic Grounded Decision Synthesis (`_synthesize_grounded_decision` in `orchestrator.py`)**:
   - When executing offline or when `--live-llm` is disabled, derives the remediation command (`rollback_config`, `flush_stale_keys`, `check_redis_pool`, `get_pr_diff`, `read_service_logs`), root-cause hypothesis, and expected outcome dynamically from the top TEMPR recall hit (`tempr.fused_top_k[0]`), `recent_pr_diff`, `reflect_live()`, and sanitized logs.
4. **Comparative Harness (`backend/eval/evaluate_harness.py` & `GET /api/v1/eval/benchmark`)**:
   - Executes two isolated passes (`stateless` vs. chronological `hindsight`) across all 20 incidents plus `INC-ADV-01` (prompt injection + credential leak).
   - Scores Root Cause Accuracy dynamically using normalized token overlap against each incident's `root_cause_actual`, `resolution_actual`, and `symptom_summary` (rejecting blind `restart_pod` guesses unless restart is part of ground truth).

---

## 3. Running & Inspecting the Harness

### CLI Mode (Offline Deterministic Benchmark — `<15s`)
```powershell
cd "D:\incident brain\backend"
uv run python -m eval.evaluate_harness --summary-only
```

### CLI Mode (Per-Incident Breakdown + Live Groq/Gemini Cascade)
```powershell
cd "D:\incident brain\backend"
uv run python -m eval.evaluate_harness --live-llm
```

### Live HTTP API Endpoint
```powershell
curl.exe -s "http://127.0.0.1:8000/api/v1/eval/benchmark"
```
