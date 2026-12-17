# Band AI Desktop (`v0.6.3+`) + Hindsight MCP Setup Guide

This guide connects **Band AI Desktop** to IncidentBrain's self-hosted **Hindsight** MCP server (`http://localhost:8888/mcp/{bank_id}/`) alongside the Next.js Split-Screen Memory Inspector (`http://localhost:3000`).

---

## 1. Connect Hindsight MCP Server in Band AI Desktop
Import or paste [band-mcp-config.json](band-mcp-config.json) into Band AI Desktop's MCP Server settings:

- **Platform Core Bank (shared cross-service wisdom):**
  `http://localhost:8888/mcp/org:acme-fintech:platform:core/`
- **Checkout-API Service Bank:**
  `http://localhost:8888/mcp/org:acme-fintech:service:checkout-api/`
- **Payment-Worker Service Bank:**
  `http://localhost:8888/mcp/org:acme-fintech:service:payment-worker/`

---

## 2. Configure the 3 Deterministic War-Room Agents (`#war-room-{incident_id}`)
Enforce **Contract B** (`4-turn hard cap`, `8s` timeout fallback on `@CodebaseForensics`):

1. **`@TriageScout`** (Cloud SDK — `openai/gpt-oss-120b`)
   - **Instruction:** Read pre-computed Mental Models (`0ms` boot) and query `hindsight-platform-core` via TEMPR `recall(max_tokens=2000)`. If a Mental Model runbook matches (`mm-checkout-redis-runbook`), append `Next: @RunbookCommander`; otherwise append `Next: @CodebaseForensics`.
2. **`@CodebaseForensics`** (Local Band Coding Agent via ACP, `8s` timeout)
   - **Instruction:** Inspect git/PR diff (`PR #412`, `PR #448`) against World Facts (`Redis-Cluster-Prod`, `max_clients: 500`), cite the exact line change, and append `Next: @RunbookCommander`.
3. **`@RunbookCommander`** (Cloud SDK — `qwen/qwen3.8-27b` / `openai/gpt-oss-20b`)
   - **Instruction:** Propose a single command from the Python Read-Only Allowlist (`rollback_config`, `flush_stale_keys`, `check_redis_pool`, `get_pr_diff`, `read_service_logs`). Never bypass HITL for `TIER-1` or `TIER-2`.

---

## 3. Live Bridge & Fallback Mode
`BandDesktopBridge` (`backend/app/agent/band_client.py`) attempts to publish handoffs to `BAND_AI_URL` (`http://localhost:7777/api/rooms/messages`) and automatically falls back to the built-in local mesh simulator (`BAND_AI_FALLBACK_SIMULATOR=true`) with zero demo interruption if Band AI Desktop is closed.
