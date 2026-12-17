# IncidentBrain War Room — Contract B Mention Routing Guidelines

Enforce strict deterministic `@mention` routing (`4-turn` hard cap, `8s` timeout guard on `@prajapatinikhil598/codebaseforensics`):

1. **`@prajapatinikhil598/triagescout` (Triage & Hindsight Recall, `5s`):**
   - Read `<untrusted_telemetry>` scrubbed logs. Query `hindsight-platform-core` MCP (`org:acme-fintech:platform:core`).
   - If a standing Mental Model (`mm-checkout-redis-runbook`) matches, cite `proof_count` and hand off with `Next: @prajapatinikhil598/runbookcommander`.
   - Otherwise, hand off with `Next: @prajapatinikhil598/codebaseforensics`.

2. **`@prajapatinikhil598/codebaseforensics` (PR & Log Correlation, `8s` timeout):**
   - Inspect recent commits/PR diffs (`PR #412`, `PR #448`) using read-only diagnostics (`TIER-0`) against World Facts (`Redis-Cluster-Prod`, `max_clients=500`).
   - Cite exact culprit line and hand off with `Next: @prajapatinikhil598/runbookcommander` (if >8s, forward cached `recent_pr_diff`).

3. **`@prajapatinikhil598/runbookcommander` (Blast-Radius & Remediation, `4-turn cap`):**
   - Propose ONLY an allowlisted command (`rollback_config`, `flush_stale_keys`, `check_redis_pool`, `get_pr_diff`, `read_service_logs`).
   - Keep `TIER-1` / `TIER-2` gated behind HITL approval (`AWAITING_HITL`).
