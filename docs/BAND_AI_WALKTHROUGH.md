# IncidentBrain × Band.ai Desktop War Room — Beginner Walkthrough & 16:9 Stage Guide

This step-by-step tutorial explains how to launch, inspect, and manually operate **Band.ai Desktop** side-by-side (`16:9`) with the **IncidentBrain Control Plane** (`http://localhost:3000`), even if this is your very first time using Band.ai.

---

## 1. What Band.ai Does in IncidentBrain

Band.ai connects three autonomous Gemini-powered SRE ACP agents inside a persistent team room (`IncidentBrain War Room`):

| Agent Mention | Role in IncidentBrain | Tools & Capabilities |
| :--- | :--- | :--- |
| **`@triagescout`** | First responder (`TRIAGING`) | Queries Hindsight 4-Network Memory (`hindsight-platform-core` MCP), inspects Mental Models & TEMPR traces |
| **`@codebaseforensics`** | Evidence investigator (`INVESTIGATING`) | Inspects PR diffs (`PR #412`, `PR #448`), log signatures, and shared dependency hops |
| **`@runbookcommander`** | Safe remediation proposer (`AWAITING_HITL`) | Proposes blast-radius-classified remediation commands (`rollback_config`, `flush_stale_keys`) requiring human approval for `TIER-1` |

When an incident runs in `hindsight` mode from the IncidentBrain UI (`http://localhost:3000`), FastAPI dispatches handoff summaries (`BandDesktopBridge.publish_handoff`) into your live Band room via `D:\CLG Software\Band\band.exe`.

---

## 2. Prerequisites Checklist (One-Time Check)

Before opening Band Desktop, confirm the local stack is running:

1. **Docker containers (`postgres` + `hindsight`)** are healthy:
   ```powershell
   docker ps --format "table {{.Names}}\t{{.Status}}"
   ```
   You should see `incidentbrain-postgres` (`:5432`) and `incidentbrain-hindsight` (`:8888`) healthy.
2. **Backend API (`:8000`) & Frontend UI (`:3000`)** respond:
   ```powershell
   curl.exe -s http://127.0.0.1:8000/health
   # Expected: {"status":"ok"}
   ```
3. **Band authentication & Gemini CLI** are ready:
   - Gemini CLI is installed at `C:\Users\praja\AppData\Roaming\npm\gemini.cmd`.
   - `D:\incident brain\.env` contains `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `GROQ_API_KEY`, and `BAND_WAR_ROOM_ID`.

---

## 3. Step-by-Step: Launching Band Desktop Side-by-Side (16:9)

### Step 1 — Run the Helper Script
Open PowerShell and run:
```powershell
cd "D:\incident brain"
powershell -ExecutionPolicy Bypass -File .\scripts\start_band_war_room.ps1
```
**What this script automatically does for you:**
1. Loads `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `GROQ_API_KEY`, and `BAND_WAR_ROOM_ID` from `.env` into the process environment.
2. Sets `GEMINI_CLI_TRUST_WORKSPACE="true"` so Band agents can read the project folder without permission stalls.
3. Starts the Band background daemon (`band.exe daemon run`) if it is not already running.
4. Executes `band.exe preflight` to verify agent runtimes (`gemini`) and MCP servers (`hindsight-platform-core`).
5. Opens the GUI app **`Band Desktop`** (`D:\CLG Software\Band\band-desktop.exe`).

### Step 2 — Sign In & Locate the War Room (First-Time UI Steps)
1. When **Band Desktop** opens, confirm your account (`prajapatinikhil598`) is signed in at the bottom-left sidebar.
2. In the left navigation bar under **Teams / Rooms**, click:
   - Team: **`incidentbrain-war-room`**
   - Room: **`IncidentBrain War Room`** (`ID: e4e3bb5e-625f-4dce-acbc-bdd5f1da10fc`)
3. Confirm all **3 member badges** appear in the room header/members panel:
   - `triagescout`
   - `codebaseforensics`
   - `runbookcommander`

### Step 3 — Arrange Your 16:9 Stage Layout (`Snap Assist`)
1. Open Chrome/Edge at **`http://localhost:3000`** and snap it to the **Left half** of your screen (`Windows + Left Arrow`).
2. Focus **Band Desktop** and snap it to the **Right half** (`Windows + Right Arrow`).
3. You now have a synchronized `16:9` split-screen War Room: **Web UI + TEMPR / Memory Defense** on the left, **Multi-Agent War Room Chat** on the right.

---

## 4. Manual Verification Tutorial (Try It Live!)

### Test A — Direct `@mention` Handoff in Band Desktop
Click the message box inside **Band Desktop** (`IncidentBrain War Room`) and paste this message, then press **Enter**:

```text
@triagescout Check Hindsight memory for shared dependencies affecting checkout-api and payment-worker on Redis-Cluster-Prod, then hand off to @runbookcommander.
```

**What to look for:**
- `@triagescout` starts typing (`thinking` indicator), queries the `hindsight-platform-core` MCP server, replies with the `Checkout-API <-> Redis-Cluster-Prod <-> Payment-Worker` dependency context, and tags `@runbookcommander` or `@codebaseforensics`.
- `@runbookcommander` responds with safe remediation options (`rollback_config` — TIER-1 HITL required) instead of dangerous `restart_pod`.

### Test B — Verify Automatic Bridge from IncidentBrain Web UI (`INC-19` -> `INC-20`)
1. In the **Left window (`http://localhost:3000`)**, select **Hindsight** mode (`INC-19`) and click **Trigger Live Incident**.
   - **Observe on Right (Band Desktop):** FastAPI's `BandDesktopBridge` posts `@TriageScout -> @CodebaseForensics` and `@CodebaseForensics -> @RunbookCommander` trace messages into the Band room automatically in real time!
   - **Observe on Left (Memory Defense):** The leaked `ghp_9x8F...` GitHub token is masked as `[REDACTED:github_token]` before reaching Band or Groq.
2. In the **Left window**, click **Approve & Verify Rollback (`INC-19`)**.
   - Hindsight executes async `retain()` + consolidation (`proof_count: 1`, creates `mm-checkout-redis-runbook`).
3. Now click **Trigger `INC-20` (`Payment-Worker` — 2 weeks later)** in the **Left window**.
   - **Observe:** `@TriageScout` boots directly from the consolidated Mental Model and routes in **1 hop** (`@TriageScout -> @RunbookCommander`) in **`<2s`** with `0` human corrections, incrementing `proof_count` from **`1 -> 2` (`strengthening`)**!

### Test C — CLI Sanity Commands (If Anything Looks Quiet)
```powershell
& "D:\CLG Software\Band\band.exe" daemon status
& "D:\CLG Software\Band\band.exe" preflight
& "D:\CLG Software\Band\band.exe" room list --team incidentbrain-war-room
```

---

## 5. Common First-Time Pitfalls & Quick Fixes

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Agent replies `GEMINI_API_KEY missing` | Band daemon was launched without `.env` vars | Kill `band.exe` daemon (`band.exe daemon stop`) and re-run `.\scripts\start_band_war_room.ps1` |
| Room messages don't appear from UI | `BAND_CLI_LIVE_DISPATCH` is `false` or Room ID mismatch | Verify `BAND_CLI_LIVE_DISPATCH=true` and `BAND_WAR_ROOM_ID=e4e3bb5e-625f-4dce-acbc-bdd5f1da10fc` in `.env` |
| `hindsight-platform-core` MCP offline | Docker Hindsight container stopped | Run `docker start incidentbrain-postgres incidentbrain-hindsight` |
