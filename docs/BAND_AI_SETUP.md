# Band AI Desktop (`v0.6.3+`) + Hindsight MCP Setup Guide

This guide documents the live **Band AI Desktop (`v0.6.3`)** configuration provisioned for **IncidentBrain** (`https://app.band.ai`).

---

## 1. Provisioned Band Agents (Gemini ACP + Hindsight MCP)
All three Contract B war-room agents are registered on Band (`prajapatinikhil598`) using the `gemini` (`0.72.1`) ACP runtime (`GEMINI_API_KEY` + `GEMINI_CLI_TRUST_WORKSPACE=true`):

| Agent | Band Handle | Agent UUID | Contract B Role |
|---|---|---|---|
| **TriageScout** | `@prajapatinikhil598/triagescout` | `5d853468-9fac-43b5-a41f-ec8c9edb93a7` | Triage & Hindsight Memory Recall (`5s`) |
| **CodebaseForensics** | `@prajapatinikhil598/codebaseforensics` | `33c5b9dc-2a5f-4506-8703-1452aa78894a` | PR Diff & Log Correlation (`8s` timeout) |
| **RunbookCommander** | `@prajapatinikhil598/runbookcommander` | `0be177bb-de32-45fa-9e18-808e339e7f15` | Blast-Radius & Remediation (`4-turn` cap) |

Role instructions & routing guidelines live in:
- [docs/band-agents/triagescout.md](band-agents/triagescout.md)
- [docs/band-agents/codebaseforensics.md](band-agents/codebaseforensics.md)
- [docs/band-agents/runbookcommander.md](band-agents/runbookcommander.md)
- [docs/band-agents/team-guidelines.md](band-agents/team-guidelines.md)

---

## 2. Hindsight MCP Integration (`stdio` Proxy → Streamable HTTP)
Band AI Desktop requires local `stdio` commands (or HTTPS) for agent MCP servers. Each Band agent is attached to `hindsight-platform-core` via [hindsight_mcp_stdio.py](../backend/app/memory/hindsight_mcp_stdio.py), configured in [band-hindsight-mcp.json](band-hindsight-mcp.json):

- **Target Hindsight MCP Bank:** `http://127.0.0.1:8888/mcp/org:acme-fintech:platform:core/`
- **Exposed Hindsight Tools:** `retain`, `recall`, `reflect`, and memory bank inspection.

*(Reference config for external HTTPS/HTTP MCP clients is also available in [band-mcp-config.json](band-mcp-config.json).)*

---

## 3. Saved Band Team & War Room
- **Band Team:** `incidentbrain-war-room` (`id: a41e364c-06ea-4d2e-b944-a4d555319576`)
- **Band Room:** `IncidentBrain War Room` (`id: e4e3bb5e-625f-4dce-acbc-bdd5f1da10fc`)
- **Backend Bridge:** `BandDesktopBridge` ([band_client.py](../backend/app/agent/band_client.py)) dispatches Contract B handoffs asynchronously via `band.exe send` into `BAND_WAR_ROOM_ID`, with instant fallback to the local simulator (`BAND_AI_FALLBACK_SIMULATOR=true`) when offline or in tests.

---

## 4. Launch Band Desktop with IncidentBrain Environment
Run the helper script so Band's `jamd` daemon receives `GEMINI_API_KEY` and `GEMINI_CLI_TRUST_WORKSPACE=true` from `.env`:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\incident brain\scripts\start_band_war_room.ps1"
```
