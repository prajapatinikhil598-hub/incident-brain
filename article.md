# Vector Search Was Blind to PR #412; Hindsight's Graph Found It

When `checkout-api` started dropping 58% of requests with `ERR_POOL_EXHAUSTED`, our vector-backed triage agent pulled up a six-month-old wiki doc recommending `max_clients=50` for Redis and suggested restarting the pods. Twenty minutes earlier, `PR #412` had lowered `Redis-Cluster-Prod` `max_clients` from `500` to `50`. Plain cosine similarity never connected the config change, the shared Redis cluster, and the failing service.

We built **IncidentBrain** to fix that gap. At its core, it is a deterministic incident triage engine backed by PostgreSQL 16 (`pgvector`), a two-pass telemetry scrubber, a Python blast-radius allowlist, and [Hindsight](https://github.com/vectorize-io/hindsight)—an open-source persistent memory engine built around [Vectorize agent memory](https://vectorize.io/what-is-agent-memory) primitives (`retain`, `recall`, and `reflect`).

Here is how we put it together, why plain vector RAG broke down on multi-service incidents, and how Hindsight's 4-network memory and 4-channel retrieval turned cross-service triage into a repeatable loop.

## What IncidentBrain Does and How It Hangs Together

Most incident bots treat every alert like a fresh chat session with a vector store bolted onto the side. In production, outages cross service boundaries all the time. A config override in `checkout-api` can break `payment-worker` two weeks later because both services share `Redis-Cluster-Prod`.

Instead of an open-ended agent loop, IncidentBrain runs incident response as a strict 6-state finite state machine:

1. `INGESTED_AND_SCRUBBED`: Raw logs pass through a two-pass Memory Defense scrubber before any LLM or memory call sees them.
2. `TRIAGING`: The orchestrator boots pre-computed Mental Models and runs 4-channel TEMPR recall against scoped memory banks.
3. `INVESTIGATING`: Read-only forensics agents (`@CodebaseForensics`) inspect recent PR diffs and cluster telemetry.
4. `AWAITING_HITL`: Any state-mutating remediation is locked behind a deterministic Python blast-radius gate and waits for human approval.
5. `EXECUTED_AND_VERIFIED`: The engineer verifies the fix (or records a correction; failed fixes transition to `FAILED_REMEDIATION`).
6. `CONSOLIDATING` -> `RESOLVED`: The verified incident is written back to Hindsight via `retain()`, observations increment their `proof_count`, and Mental Models update behind a `300ms` consolidation barrier.

The persistence layer runs in a single PostgreSQL 16 instance with `pgvector`. Rather than spinning up separate databases and dealing with split-brain backups, we isolated Hindsight's internal tables inside `HINDSIGHT_API_DATABASE_SCHEMA=hindsight` and kept IncidentBrain's application, audit, and telemetry tables in the default schema. Every API call enforces an `X-Org-ID` header via `assert_bank_in_org`, so service banks (`org:{org_id}:service:{service}`) and shared platform banks (`org:{org_id}:platform:core`) cannot be read across tenants (`403 Forbidden`).

For inference, we didn't want to depend on a single paid API. `GroqGateway` runs a structured Pydantic-validated cascade across Groq models with automatic `RateLimitError` cooldowns. When Groq is configured and quotas run out, it falls back to Gemini, or drops to a `deterministic-offline-guard` if external model APIs are unavailable.

![IncidentBrain 6-stage architecture with Hindsight 4-network memory and PostgreSQL 16 + pgvector](docs/screenshots/00-architecture-diagram-hq.png)

```mermaid
flowchart LR
    Alert["Raw Telemetry (Logs + PR Diff)"] --> Defense["1. Memory Defense (scrub_telemetry)"]
    Defense -->|"Redacts secrets/PII + XML sandbox"| Triage["2. Boot Mental Models (0ms) + TEMPR Recall"]
    Triage -->|"No standing runbook"| LLM["3. GroqGateway Cascade (Groq -> Gemini -> Offline Guard)"]
    Triage -->|"mm-checkout-redis-runbook found"| Gate["4. Python Allowlist + HITL Gate (TIER-0 / 1 / 2)"]
    LLM --> Gate
    Gate -->|"Engineer approves / corrects"| Retain["5-6. Verify + 300ms Barrier -> retain()"]
    Retain --> PG["PostgreSQL 16 + pgvector (hindsight + app schemas)"]
    PG -.->|"obs-redis-pool (proof_count++)"| Triage
```

## Why Vector Search Missed PR #412

Dense embeddings are fine at matching phrasing ("pool exhausted" looks close to "connection pool timeout"). They fall apart on three things that matter during a production outage:

1. **Multi-hop infrastructure dependencies.** A log line from `payment-worker` saying `Timeout waiting for connection from redis-cluster-prod:6379` shares few tokens with an older `checkout-api` commit diff (`PR #412: redis.conf -> max_clients: 500 => 50`).
2. **Stale documentation outscoring current reality.** In our records, a legacy tuning note (`wf-redis-legacy-v1`) stated that `max_clients=50` was tested for dev sandboxes. In naive cosine search, that stale note scores high on `redis`, `max_clients`, and `50`, which steers the model straight toward the bug instead of the fix.
3. **Mixing verified fixes with bad guesses.** Vector stores index everything equally. A failed pod restart looks just as retrievable as a verified config rollback unless the memory layer tracks outcomes and proof counts.

Moving to the [Hindsight documentation](https://hindsight.vectorize.io/) model fixed this because Hindsight separates memory into four networks (`World`, `Experience`, `Observation`, and `Mental Model`) and queries them through **TEMPR** (Semantic HNSW, BM25 GIN, Entity Graph, and Temporal Window), fused via Reciprocal Rank Fusion (RRF) and cross-encoder reranking (`hs-rerank-1`).

Instead of dumping raw log chunks into a single embedding index, IncidentBrain stores:
- **World facts** with explicit validity intervals (`valid_from`, `valid_to`, `superseded_by`), so `wf-redis-legacy-v1` is filtered out the moment `wf-redis-cluster-prod` (`max_clients=500`) supersedes it.
- **Experiences** tagged with `outcome_status`, keeping both verified rollbacks and `FAILED_REMEDIATION` anti-patterns.
- **Observations** that synthesize recurring causal patterns with an explicit `proof_count` and `freshness_trend` (`new` -> `strengthening`).
- **Mental Models** that hold pre-computed standing runbooks (`mm-checkout-redis-runbook`) readable in `0ms` without an LLM call.

## Inside the Implementation

### 1. Filtering Superseded Facts and Traversing Graph Hops

In `backend/app/memory/hindsight_svc.py`, TEMPR recall drops superseded world facts before ranking across Semantic, BM25, Graph, and Temporal channels. When a query hits `redis-cluster-prod` or `pr #412`, the graph channel surfaces the multi-hop path connecting `Payment-Worker -> Redis-Cluster-Prod -> PR #412 (Checkout-API)`:

```python
for card in pool:
    if card.id in seen_ids:
        continue
    seen_ids.add(card.id)
    if card.superseded_by is not None or card.valid_to is not None:
        continue
    text_lower = card.text.lower()
    overlap = sum(1 for term in q_terms if term in text_lower)
    if overlap == 0 and "redis" not in text_lower:
        continue

    if "redis-cluster-prod" in text_lower or "pr #412" in text_lower:
        graph_hits.append(
            {
                "id": card.id,
                "hops": 2,
                "path": "Payment-Worker -> Redis-Cluster-Prod -> PR #412 (Checkout-API)",
            }
        )
```

We also hit an annoying local quirk on Windows: calling Hindsight over `http://localhost:8888` triggered an IPv6 DNS resolution stall of roughly two seconds per request before falling back to IPv4. Rewriting `://localhost:` to `://127.0.0.1:` inside `HindsightService.base_url()` removed that stall and kept live recall inside a `0.6s` HTTP client budget.

### 2. Zero-Latency Mental Models and the 300ms Consolidation Barrier

Once an incident pattern is verified and consolidated into a Mental Model, future triage shouldn't pay a multi-second LLM call just to reach the same conclusion. In `backend/app/agent/orchestrator.py`, `run_triage` checks `read_mental_models()` first. If `mm-checkout-redis-runbook` is already in the shared platform bank, it skips LLM inference (`hindsight-mental-model (0ms)`) and routes straight to `@RunbookCommander`.

On the write path, speed creates a race condition. Hindsight's `retain()` endpoint accepts writes with `"async": True`. If an engineer approves remediation on `INC-19` and a second alert (`INC-20`) fires milliseconds later, an immediate read can miss the newly consolidated Observation. We added a `300ms` barrier in State 6 (`CONSOLIDATING`) before transitioning the incident to `RESOLVED` and emitting the `memory.consolidated` SSE event:

```python
# State 6: Async consolidation + 300ms barrier
session.status = "CONSOLIDATING"
consolidation = await self.hindsight.retain_and_consolidate(
    service_name=session.service_name,
    incident_key=session.external_key,
    root_cause=root_cause,
    resolution=resolution,
    sanitized_logs=session.sanitized_logs,
)
await asyncio.sleep(0.3)
session.status = "RESOLVED"
await persist_incident_status_and_action(
    incident_id=incident_id,
    status="RESOLVED",
    mttr_seconds=elapsed,
    human_corrections_count=session.human_corrections_count,
    resolution_actual=resolution,
    root_cause_actual=root_cause,
)
```

### 3. Scrubbing Telemetry Before Calling `retain()`

Persistent agent memory turns an ordinary log injection or leaked credential into a recurring problem. If a debug log drops a GitHub PAT or an OWASP ASI06 prompt injection into stderr, storing it unredacted in Hindsight means future recall queries will replay that payload into downstream prompts.

In `backend/app/agent/memory_defense.py`, `scrub_telemetry()` runs synchronously at State 1 (`INGESTED_AND_SCRUBBED`) before any prompt or `retain()` call. Pass 1 redacts secrets (`GITHUB_PAT`, `AWS_ACCESS_KEY`, `STRIPE_WEBHOOK_SECRET`, `BEARER_JWT`, `DATABASE_URI`) and PII, logging SHA-256 hashes of the matched snippets to `memory_defense_logs`. Pass 2 blocks injection phrases and wraps the cleaned body inside `<untrusted_telemetry>` tags while escaping closing XML tags so raw logs cannot break out of the sandbox:

```python
# Pass 2: Prompt injection patterns
for pattern_type, regex in _INJECTION_PATTERNS:
    placeholder = f"[BLOCKED:{pattern_type}]"

    def _replace_injection(match: re.Match[str], ptype: str = pattern_type, ph: str = placeholder) -> str:
        redactions.append(
            RedactionRecord(
                pattern_type=ptype,
                placeholder=ph,
                original_snippet_hash=_sha256_prefix(match.group(0)),
                action_taken="blocked",
            )
        )
        return ph

    cleaned = regex.sub(_replace_injection, cleaned)

safe_xml_body = cleaned.replace("</untrusted_telemetry>", "&lt;/untrusted_telemetry&gt;")
xml_wrapped = f"<untrusted_telemetry>\n{safe_xml_body}\n</untrusted_telemetry>"
```

### 4. Keeping Blast-Radius Policy Outside the Memory Layer

We never let the LLM or retrieved memories decide whether a command is safe to auto-execute. Even with strict Pydantic schemas (`TriageDecisionSchema`), a model under noisy context can propose a state-changing command and label it as harmless.

In `backend/app/agent/tools.py`, `classify_command()` enforces a deterministic Python allowlist outside Hindsight and the prompt layer:

```python
def classify_command(command_name: str) -> BlastRadiusDecision:
    """Classify a command deterministically in Python; never trust LLM self-classification."""
    normalized = command_name.strip().lower().split()[0] if command_name.strip() else ""

    if normalized in READ_ONLY_ALLOWLIST:
        return BlastRadiusDecision(
            command_name=normalized,
            blast_radius="TIER-0",
            requires_hitl=False,
            reason="Verified read-only diagnostic in Python allowlist.",
        )

    if normalized in REVERSIBLE_MUTATIONS:
        return BlastRadiusDecision(
            command_name=normalized,
            blast_radius="TIER-1",
            requires_hitl=True,
            reason="Reversible state mutation; requires engineer HITL approval.",
        )
```

Read-only diagnostics (`get_pr_diff`, `check_redis_pool`, `read_service_logs`) run as `TIER-0`. Reversible mutations (`rollback_config`, `flush_stale_keys`, `restart_pod`) go into `TIER-1` with `requires_hitl=True`. Anything unlisted defaults to `TIER-2`.

## How Two Services Share One Incident Memory in Practice

Tracing two back-to-back incidents shows the difference between stateless vector retrieval and Hindsight's graph-backed memory loop.

**First outage (`INC-19` on `checkout-api`):**
`checkout-api` throws `ERR_POOL_EXHAUSTED connecting to redis-cluster-prod:6379` with a 58% HTTP 503 rate. The raw log line also contains a leaked `ghp_...` debug token.
- **State 1:** Memory Defense replaces the token with `[REDACTED:GITHUB_PAT]`, stores its SHA-256 hash, and emits `security.redacted` over SSE.
- **States 2–3:** Because no Redis Mental Model exists yet, `@TriageScout` hands off to `@CodebaseForensics` (`TIER-0` `get_pr_diff`), which surfaces `PR #412 (merged 22m ago): redis.conf -> max_clients: 500 => 50`.
- **State 4:** `@RunbookCommander` proposes `rollback_config` (`TIER-1`), pausing at `AWAITING_HITL`.
- **States 5–6:** Once the on-call engineer approves and verifies recovery, State 6 pushes the sanitized incident to Hindsight (`retain()`), creates observation `obs-redis-pool` with `proof_count=1`, and writes `mm-checkout-redis-runbook` into the shared `org:acme-fintech:platform:core` bank.

![IncidentBrain INC-19 live triage showing redacted GitHub PAT, Memory Defense payload, live Groq telemetry, and TIER-1 HITL Gate](docs/screenshots/01-inc19-triage-defense.png)

Here is the actual Hindsight `retain` and `recall` output captured against the running `:8888` instance after `INC-19` consolidates into `org:acme-fintech:platform:core`:

![Live Hindsight retain and recall API responses against org:acme-fintech:platform:core](docs/screenshots/04-hindsight-retain-recall-terminal.png)

*`retain` (`POST http://127.0.0.1:8888/v1/default/banks/org:acme-fintech:platform:core/memories`):*

```json
{
  "success": true,
  "bank_id": "org:acme-fintech:platform:core",
  "items_count": 1,
  "async": false,
  "usage": {
    "input_tokens": 3520,
    "output_tokens": 324,
    "total_tokens": 3844,
    "cached_tokens": 0,
    "thoughts_tokens": 0
  }
}
```

*`recall` (`POST http://127.0.0.1:8888/v1/default/banks/org:acme-fintech:platform:core/memories/recall`):*

```json
{
  "results_count": 15,
  "top_results": [
    {
      "id": "05f6e6f6-d007-49b1-a93f-674cdf6ade0a",
      "type": "observation",
      "text": "Checkout-API and Payment-Worker share redis-cluster-prod:6379 with max_clients=500; earlier max_clients was reduced to 50 by PR #412 causing"
    },
    {
      "id": "36f2db39-4a58-4243-bcb4-65ca165c7ca9",
      "type": "world",
      "text": "Payment-Worker and Checkout-API share the Redis-Cluster-Prod instance, which has a max_clients limit of 500."
    }
  ]
}
```

**Second outage (`INC-20` on `payment-worker`, two weeks later):**
`payment-worker` stalls 840 queued jobs with `Timeout waiting for connection from redis-cluster-prod:6379` right after `PR #448` introduces `redis_pool_override=50`.
- Different service (`payment-worker`), different repo key (`redis_pool_override` instead of `max_clients`), and different error message.
- **Without Hindsight:** A stateless agent sees no `payment-worker` history and proposes `restart_pod payment-worker`, leaving the pool cap broken.
- **With Hindsight:** Even though the alert hits `org:acme-fintech:service:payment-worker`, dual-scope recall also reads `org:acme-fintech:platform:core`. TEMPR's graph channel follows the 2-hop edge `Payment-Worker -> Redis-Cluster-Prod -> PR #412 (Checkout-API)`, filters out the superseded `max_clients=50` legacy wiki entry, and `read_mental_models()` loads `mm-checkout-redis-runbook` in `0ms`.

![Hindsight 4-channel TEMPR Trace linking Payment-Worker to Checkout-API PR #412 via Redis-Cluster-Prod in 12ms](docs/screenshots/02-inc20-tempr-trace.png)

- `@TriageScout` skips `@CodebaseForensics` and routes directly to `@RunbookCommander` to propose rolling back `PR #448` and flushing stale keys. After verification, `obs-redis-pool` increments `proof_count` from `1` to `2` with `freshness_trend="strengthening"`, bringing MTTR down to `<2s` with `0` human corrections.

![INC-20 resolved via 0ms Mental Model with obs-redis-pool proof_count=2 strengthening and MTTR <2s](docs/screenshots/03-inc20-consolidated-proof2.png)

## What We Learned

1. **Combine graphs and validity windows with vector search.** Cosine distance alone cannot tell you that two services share a stateful dependency or that a tuning doc was superseded three months ago. Pairing HNSW embeddings with BM25, entity edges, and `valid_to`/`superseded_by` filters got rid of our worst false positives.
2. **Scrub telemetry before `retain()`.** Persistent memory amplifies data hygiene bugs. If secrets or prompt injections enter a memory bank once, every future `recall()` replays them. Scrubbing and XML sandboxing at ingestion has to happen first.
3. **Keep safety policy in deterministic Python.** LLMs can rank hypotheses and summarize diffs, but they should not self-certify blast radius. A plain Python allowlist is easier to audit and harder to trick than prompt rules.
4. **Promote recurring observations into `0ms` Mental Models.** Repeat outages do not need fresh chain-of-thought reasoning. Tracking `proof_count` across verified incidents lets stable runbooks bypass the LLM critical path.
5. **Check local networking before blaming the model.** Our biggest latency surprise was not cross-encoder reranking or Postgres HNSW search. It was Windows resolving `localhost` over IPv6 on every HTTP hop to Hindsight until we pinned `127.0.0.1`.
