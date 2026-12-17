# Flightdeck — Architecture Reference Document (ARD)

> Companion to `CONCEPT.md` (why), `PRD.md` (what), `SPEC.md` (exact schemas & formats) and `IMPLEMENTATION_PLAN.md` (in what order).
> This document defines **how the system is structured**, the **interfaces between parts**, and the **architecture decisions** (with reasons).
> Meko tool names come from the Meko MCP server reference (docs.mekodata.ai, Dec 2026). Items marked **[VERIFY]** are confirmed in Phase 0.

---

## 1. Architectural goals (quality attributes)

In priority order. When two conflict, the higher one wins.

1. **Fairness** — setups differ **only** in context handling. Same tickets, assignment, model, prompts and tools.
2. **Determinism & reproducibility** — same seed and config ⇒ same scenario, same ticket order, same scores (up to LLM nondeterminism, minimized with temperature 0).
3. **Measurability** — every LLM call and every Meko call is logged at the source with tokens and latency.
4. **Cost discipline** — zero spend. Free tiers are protected during development (LLM response cache, fake Meko backend).
5. **Simplicity** — few moving parts. Judges and a solo developer must both understand it.
6. **Demo reliability** — the demo replays recorded runs. Nothing live can break on camera.

## 2. System context

```
                 ┌──────────────────────────────────────────────────────┐
                 │                    Flightdeck                        │
 Scenario seed ─▶│  Scenario & World Sim ─▶ Orchestrator ─▶ Agents      │──▶ results/ (logs, scores, REPORT.md)
                 │          │                    │           │          │
                 │          ▼                    ▼           ▼          │
                 │     Ground truth        Governance   Context layer   │
                 │          │             (approval,    (B0 / B1 / M)   │
                 │          ▼              expiry)          │           │
                 │       Scorer                             ▼           │
                 └───────────────────────────────── Meko adapter ──────┘
                        │                                   │
                        ▼                                   ▼
             LLM endpoint (OpenAI-compatible)        Meko Cloud (MCP)
             Gemini Flash-Lite / Groq (dev, demo)    datapacks, memory,
             vLLM on Kaggle (benchmark)              knowledge, conversations,
                                                     traces, artifacts
                        ▲
                        │
             Dashboard (FastAPI + React) ◀── reads results/ logs (replay)
             Human supervisor (dashboard buttons / Claude Desktop on same datapack)
```

## 3. Component architecture

| # | Component | Responsibility | Depends on |
|---|---|---|---|
| C1 | **Scenario generator** | Seed → crisis timeline (true state over time), documents (bulletins, partner notices, policies), passengers, bookings, tickets | — |
| C2 | **Ground truth engine** | True resolution per ticket at its timestamp; situation keys | C1 |
| C3 | **World simulator** | Simulated clock; injects bulletins/change events at their timestamps; owns mutable seat/hotel availability. In **concurrency mode**, a discrete-event scheduler that tracks agent busy time in simulated time | C1 |
| C4 | **Tool layer** | Deterministic tools: `booking_lookup`, `flight_availability`, `compensation_rules`, `doc_search` (setup-specific backend) | C3, C6 |
| C5 | **Agent runtime** | A bounded step loop. Each step = one LLM call that returns JSON: a tool call or a final answer | C4, C6, C8 |
| C6 | **Context layer** | Builds each agent's context and stores learnings. Three implementations: B0, B1, M (+ M-auto flag) | C7 |
| C7 | **Memory backend** | `MekoBackend` (real, via MCP) and `FakeBackend` (in-memory, same interface) | Meko / — |
| C8 | **LLM client** | OpenAI-compatible calls; JSON validation; retries; **response cache**; usage capture | endpoint |
| C9 | **Governance** | Approval queue, simulated/interactive supervisor, fix & fact registry, expiry, **claims** (in-flight investigations, concurrency mode) | C6, C7 |
| C10 | **Orchestrator** | Deterministic event loop: time order, ticket assignment, escalation routing, run lifecycle (setup/reset/teardown) | all above |
| C11 | **Telemetry** | Append-only JSONL logs: LLM calls, Meko calls, events, resolutions | — |
| C12 | **Scorer & reporter** | Correctness, consistency, staleness, rediscovery, **false/missed reuse**; **paired bootstrap CIs**; cached/uncached token and latency-split tables; charts; `REPORT.md`; artifact upload | C2, C11 |
| C13 | **Benchmark runner** | CLI + Kaggle notebook: run matrix (setup × seed × N), resume, export | C10, C12 |
| C14 | **Dashboard** | FastAPI (SSE replay from logs) + React UI (Storm Ops, comparison, results) | C11, C12 |

## 4. Key interfaces (Python, simplified)

```python
# C8 — LLM client
class LLMClient(Protocol):
    def complete_json(self, messages: list[Msg], schema: type[BaseModel],
                      *, run_ctx: RunCtx, agent: str, step: int) -> tuple[BaseModel, Usage]: ...
    # Logs every call (C11). Cache key = hash(model, messages, schema, temperature).

# C7 — Memory backend (one instance = one datapack)
class MemoryBackend(Protocol):
    def add(self, text: str, *, agent_id: str, metadata: dict) -> str: ...      # memory_add -> id
    def search(self, query: str, *, limit: int) -> list[MemoryHit]: ...          # memory_search / context_search
    def promote(self, ids: list[str]) -> None: ...                               # memory_promote [VERIFY]
    def update(self, id: str, text: str, *, agent_id: str) -> None: ...          # memory_update
    def delete(self, id: str, *, agent_id: str) -> None: ...                     # memory_delete_by_id
    def upload_docs(self, docs: list[Doc]) -> None: ...                          # knowledgebase_upload_document + status poll
    def kb_search(self, query: str, *, limit: int) -> list[DocHit]: ...          # knowledgebase_search
    def log_turn(self, conv_id: str, *, input: str, output: str,
                 reasoning: str, plan: list[str], metadata: dict) -> None: ...   # conversation_add_message
    def track_tokens(self, conv_id: str, usage: Usage, *, name: str) -> None: ...# track_token_usage
    def reset(self) -> None: ...                                                 # datapack delete/create or delete_all

# C6 — Context strategy (one per setup)
class ContextStrategy(Protocol):
    name: Literal["B0", "B1", "M", "M_auto"]
    def setup(self, scenario: Scenario, agents: list[str]) -> None: ...
    def on_document(self, doc: Doc, facts: list[SituationFact]) -> None: ...
    def build_context(self, agent: str, ticket: Ticket, query: str) -> ContextBlock: ...
    def on_resolution(self, agent: str, ticket: Ticket, res: Resolution) -> None: ...
    def on_fix_proposed(self, fix: FixProposal) -> None: ...      # M: -> approval queue
    def on_fix_approved(self, fix: FixProposal) -> None: ...      # M: add + promote
    def on_change(self, change: ChangeEvent) -> None: ...         # M: expiry; baselines: nothing extra
    def teardown(self) -> None: ...

# C5 — Agents
class Agent(Protocol):
    id: str
    def handle(self, ticket: Ticket, ctx: ContextStrategy, tools: Tools) -> AgentOutcome: ...
    # AgentOutcome = Resolution | Escalation(reason, evidence)
```

**Rule:** agents never import Meko or a specific setup. They only call `ctx.build_context(...)` and the tools. This is what makes the comparison fair.

## 5. Agent runtime design

- **Step protocol (provider-independent):** each LLM step returns JSON validated by Pydantic:
  - `{"action": "tool", "tool": "<name>", "args": {...}}`, or
  - `{"action": "reuse_check", "fix_id": "...", "decision": "apply"|"distinguish", "matched_conditions": [...], "mismatch": "..."}`, or
  - `{"action": "final", "resolution": {...}}`, or
  - `{"action": "escalate", "reason": "...", "evidence": [...]}` (frontline only), or
  - `{"action": "wait_for_claim", "claim_id": "..."}` (frontline, concurrency mode, M only).
- **Applicability check (ADR-15):** if the context contains a stored fix, the runtime **requires** a `reuse_check` step before `final`. A `final` that cites a fix without a preceding `apply` decision is rejected and retried. Each fix carries explicit **preconditions** (route, connection carrier, time window, passenger type), so the check compares stated conditions to the passenger's details from `booking_lookup`.
  - We do **not** depend on native function-calling, because it varies across Gemini, Groq and vLLM.
- **Step budgets:** frontline ≤ 4 steps; specialist ≤ 8 steps; situation agent = 1 step per document. If a budget runs out, the ticket is marked failed (frontline escalates first).
- **Prompts:** versioned files `agents/prompts/<agent>.v<N>.md`, each with one `{context}` slot. Everything else is identical across setups.
- **Roles:**
  - **Frontline (N instances):** understand → search context → resolve or escalate.
  - **Specialist (1):** investigate with `doc_search` + tools → resolution + `FixProposal` (situation key, rule text, cited documents).
  - **Situation (1):** document → `SituationFact[]` + `ChangeEvent[]`.

## 6. Context strategies — what each setup does

| Hook | B0 (no Meko) | B1 (private memory) | M (shared) / M-auto |
|---|---|---|---|
| Storage topology | Local only | **One datapack per agent** (N frontline + specialist) | **One shared datapack** |
| `on_document` | Append to the in-prompt document log | Upload doc to every agent's KB; each datapack gets the situation facts via `memory_add` | Upload doc once; situation facts via `memory_add` (immediately searchable) |
| `build_context` | All documents so far + policies + full escalation history | `context_search` in the **agent's own** datapack (top-k) | `context_search` in the shared datapack (top-k), filtered through the registry (no outdated or unapproved items) |
| `on_resolution` | — | Store the agent's own fix in its own datapack | Log the turn (conversation) + `track_token_usage` |
| Fix proposal | — | Specialist's fix returns to the escalating agent only | M: → approval queue. M-auto: add + promote immediately |
| `on_change` | Change doc appended (no expiry) | Change doc uploaded (no expiry) | Expiry: registry marks affected items; `memory_update` → `[OUTDATED]` or delete |

**k** (search results), chunk budget and step budgets are identical wherever comparable. Logged per call.

## 7. Key flows

### 7.1 Ticket lifecycle (all setups)
```
Orchestrator(t) ─▶ assign ticket → frontline[i] (round-robin, fixed)
frontline: build_context → LLM step(s) → tool calls → Resolution | Escalation
   Escalation ─▶ specialist: build_context → investigate (≤8 steps) → Resolution + FixProposal
      FixProposal ─▶ ctx.on_fix_proposed ─▶ (M) ApprovalQueue
Resolution ─▶ responder (template) ─▶ Telemetry ─▶ Scorer (offline)
```

### 7.2 Document / change flow
```
WorldSim(t) emits Doc ─▶ situation agent ─▶ SituationFact[] + ChangeEvent[]
   ─▶ ctx.on_document(doc, facts)
   ─▶ for each ChangeEvent: ctx.on_change(change) ─▶ (M) Registry → expire items
```

### 7.3a Reuse flow (B1 and M)
```
frontline: build_context → hits include fix F (with preconditions)
   → reuse_check(F): booking details vs F.preconditions
       apply       → final(resolution from F, cited_ids=[F])        [scorer: false-reuse if wrong/outdated]
       distinguish → continue investigating / escalate              [scorer: missed-reuse if F actually applied]
```

### 7.3b Concurrency mode with claims (gated stretch, M only)
```
Discrete-event loop (simulated time; ties broken by (time, event_type, ticket_id)):
  ticket arrives → free frontline agent? else queue
  frontline escalates situation K:
     M: claim exists for K and is active? → wait_for_claim (agent freed; ticket parked)
        else → backend.add("CLAIM K by specialist @t") + Registry(claim) → specialist investigates
  specialist done → FixProposal → approval → claim released → parked tickets for K resume with the fix
  B0/B1: no claims → every escalation of K starts a new investigation
Agent busy time = steps × step_cost + tool_calls × tool_cost (simulated, configurable)
```

### 7.3 Approval flow (M)
```
FixProposal ─▶ ApprovalQueue ─▶ SimulatedSupervisor (approve/reject only, after latency L tickets)
   approve ─▶ backend.add(fix) ─▶ backend.promote([id]) ─▶ Registry(status=approved)
   reject  ─▶ Registry(status=rejected); nothing written to Meko
Interactive mode: dashboard buttons call the same functions.
```

## 8. Data model (core)

```
Scenario        seed, hub, sim_start, sim_end, situations[], documents[], tickets[]
Situation       key, description_truth, resolution_timeline[(t_from, t_to, Resolution)]
Doc             id, t, kind(bulletin|partner_notice|policy), text
SituationFact   id, key, text, valid_from, source_doc
ChangeEvent     t, affected_keys[], new_resolution|None, source_doc
Ticket          id, t, channel, passenger_id, booking_ref, text, situation_key_truth
Resolution      rebook_option, waiver_code, hotel, meals, compensation_eur, cited_ids[], escalated
FixProposal     id, situation_key, rule_text, preconditions{route, carrier, time_window, passenger_type,...}, cited_docs[], proposed_by, t
ReuseDecision   ticket_id, agent, fix_id, decision(apply|distinguish), matched_conditions[], mismatch
Claim           id, situation_key, owner(specialist), started_t, status(active|released|expired), meko_id
RegistryEntry   meko_id, kind(fact|fix|claim), situation_key, status(proposed|approved|rejected|outdated|active|released), version
CallLog         run_id, setup, seed, n_agents, mode(seq|concurrent), ticket_id, agent, step, prompt_tok,
                cached_prompt_tok, uncached_prompt_tok, completion_tok, latency_ms, model, response_cache_hit, ok
MekoCallLog     run_id, tool, latency_ms, n_results, ok
TicketTiming    ticket_id, llm_ms, meko_ms, tool_ms, other_ms, sim_arrival, sim_resolved (concurrency mode)
```

`situation_key_truth` and `resolution_timeline` are **never** visible to agents. Only the scorer and the simulated supervisor read them.

## 9. Meko datapack topology

```
B1 (private):  dp_<run>_fl1   dp_<run>_fl2   …   dp_<run>_flN   dp_<run>_spec
               (each: KB docs + own facts + own fixes)            ≤ 10 datapacks on free tier

M / M-auto:    dp_<run>_shared
               KB docs (indexed once) + situation facts + promoted approved fixes
               + conversations (minimal) + token usage + artifacts (report)
```

Each run creates its datapacks and deletes them at teardown (`datapack_create` / `datapack_delete`). Runs execute sequentially to stay under the 10-datapack cap.

## 10. Deployment views

| View | LLM | Meko | Where |
|---|---|---|---|
| **Dev** | Gemini Flash-Lite (cached responses), or a local 7–9B model via Ollama on the borrowed RTX 5050 laptop (8 GB VRAM) | `FakeBackend` by default; real Meko for integration checks | MacBook Air (+ RTX 5050 laptop when available) |
| **Benchmark** | One open ~14B model (4-bit) on vLLM (OpenAI-compatible); prefix-cache stats captured | Real Meko | Kaggle notebook (2× T4, internet), runs sequentially, resumable. Fallback: an 8B model on the RTX 5050 laptop |
| **Demo** | Recorded run (replay); optional live mode with Groq/Gemini | Real Meko (portal shown for traces) | Local dashboard, screen-recorded |

## 11. Architecture decision records (ADR)

| ADR | Decision | Reason | Consequence |
|---|---|---|---|
| ADR-01 | **Deterministic orchestrator**, not an LLM router | Fairness and reproducibility; no hidden token spend on routing | "Parallel" agents are logical; tickets are processed in timestamp order |
| ADR-02 | **Structured JSON resolutions + template replies** | Objective scoring by code; no tokens spent on prose | Reply text is plain but consistent |
| ADR-03 | **JSON step protocol** instead of native function-calling | Works identically on Gemini, Groq and vLLM | Slightly more prompt text; validated by Pydantic |
| ADR-04 | **B1 = one datapack per agent** | `memory_search` returns all of a user's memories regardless of `agent_id`; a separate datapack is the only documented hard isolation | More datapacks; runs must be sequential. **Phase 0 verified:** `agent_id` does not filter (kept); the cap of 10 was free-tier only. `memory_search(run_id=<conversation_id>)` *does* filter, but `context_search` has no such filter, so separate datapacks stay |
| ADR-05 | **Approval = `memory_promote`** | Matches Meko's own model of moving private memory into Collective Memory | One-way: expiry can't un-promote → ADR-06. **Phase 0 verified:** promote works from code with no confirmation (owner role). Promoted memories are found only by `knowledgebase_search` (not `context_search`), so M retrieval must add a KB query — see SPEC §7.1 |
| ADR-06 | **Local registry for status (approved / outdated)** + `memory_update`/delete in Meko | No documented metadata filter in search; promotion is one-way | Client-side filtering of search hits by registry; documented in methodology. **Phase 0 verified:** promoted memories can't be updated or deleted (`memory_is_promoted`) and lose our `metadata`, but keep `memory_id` — so the registry (keyed by `memory_id`) is the only expiry mechanism for promoted fixes; `memory_update` works for private ones |
| ADR-07 | **Situation facts via `memory_add`**, documents via KB | KB indexing is asynchronous; facts must be usable immediately during a crisis | Gives the situation agent a real job |
| ADR-08 | **Our own call log is the source of truth for tokens**; Meko traces + `track_token_usage` are proof and visualization | No documented trace-read API | Analysis never depends on the portal |
| ADR-09 | **Minimal `conversation_add_message` in benchmark runs** | It triggers Meko-side LLM extraction we can't count | Fewer portal traces in benchmark runs; demo runs log fully |
| ADR-10 | **LLM response cache + FakeBackend in dev** | Protects Gemini's ~500 requests/day and Meko's search quota during debugging | Cache disabled for benchmark runs (flag recorded) |
| ADR-11 | **OpenAI-compatible client** | One code path for Gemini, Groq and vLLM | Some provider features unused |
| ADR-12 | **Replay-first dashboard** | Demo reliability; free-tier rate limits | Live mode is P1 only |
| ADR-13 | **MCP (streamable HTTP) via the Python MCP SDK**, behind `MekoBackend` | MCP is Meko's documented, complete interface; a REST "Datapack API" exists but is less documented **[VERIFY]** | Swap transport later without touching agents |
| ADR-14 | **No agent framework** (LangGraph/CrewAI/AutoGen); own step loop | Frameworks add hidden system prompts and tool schemas that pollute token measurement, weaken determinism and blur fairness | ~300–500 lines of our own runtime; every token is attributable |
| ADR-15 | **Mandatory applicability check** before reusing a fix; fixes carry explicit preconditions | Reuse is only valuable if correct. Makes false reuse measurable instead of hidden | Adds one step (tokens counted as M's real cost); enables the false/missed-reuse metrics |
| ADR-16 | **Concurrency as a discrete-event simulation**, not real threads | Realistic overlap of work (simultaneous duplicate investigations) while keeping runs deterministic and comparable | Simulated durations are a model; they are documented and configurable |
| ADR-17 | **Claims stored as memories** (`memory_add`) + registry status | Uses shared memory itself as the coordination signal; visible in the Meko portal | Claims need expiry (timeout) to avoid deadlock; only in M |
| ADR-18 | **Paired bootstrap CIs per seed** as the reporting standard | Seeds differ in difficulty; pairing removes that variance; CIs make "no difference" reportable | Requires ≥10 seeds for the main table (5 for secondary groups, stated) |
| ADR-19 | **Report cached and uncached input tokens separately** | Prefix caching (vLLM/Gemini) makes long baseline prompts cheaper in practice; hiding it would overstate savings | Two token columns in every results table |

## 12. Testing strategy

| Layer | Tests |
|---|---|
| Generator | Same seed ⇒ same hash; every situation is resolvable from the documents (checked by an **oracle agent** that reads truth) |
| Scorer | Oracle resolutions score 1.0; random/empty resolutions score ≈ 0; consistency and staleness unit cases |
| Context strategies | Isolation tests: in B1, agent A can never retrieve agent B's memory; in M, unapproved and outdated items never appear in context |
| Backends | `FakeBackend` and `MekoBackend` pass the same contract test suite (the Meko version is skipped without credentials) |
| Runtime | Step-budget enforcement; JSON retry; cache hit/miss logging; `final` citing a fix without `apply` is rejected |
| Reuse | Near-miss fixture: a fix with mismatching preconditions must not be applied by the oracle path; scorer flags false and missed reuse correctly |
| Statistics | Bootstrap CI on synthetic data with a known difference recovers it; a CI crossing zero is reported as "no significant difference" |
| Concurrency | Same seed ⇒ identical event order; an active claim prevents a second investigation; claims expire on timeout |
| End-to-end | One small scenario (10 tickets) per setup runs green in CI on `FakeBackend` + recorded LLM responses |

## 13. Repository layout

```
flightdeck/
├── docs/            CONCEPT.md PRD.md ARD.md IMPLEMENTATION_PLAN.md meko-api-notes.md METHODOLOGY.md
├── flightdeck/
│   ├── scenario/    generator.py  templates/  truth.py  world.py
│   ├── tools/       booking.py flights.py compensation.py docsearch.py
│   ├── llm/         client.py cache.py
│   ├── memory/      base.py fake.py meko.py
│   ├── context/     base.py b0.py b1.py shared.py      # shared.py covers M and M-auto
│   ├── agents/      runtime.py frontline.py specialist.py situation.py prompts/
│   ├── governance/  approval.py registry.py expiry.py supervisor.py claims.py
│   ├── sim/         scheduler.py                         # discrete-event concurrency mode
│   ├── orchestrator.py  responder.py  telemetry.py
│   ├── scoring/     score.py reuse.py stats.py aggregate.py report.py charts.py
│   └── cli.py
├── bench/           kaggle_benchmark.ipynb  configs/
├── web/             api/  ui/
├── results/         (aggregates committed; raw logs git-ignored except one demo run)
└── tests/
```

## 14. Open architecture questions (resolved in Phase 0)
1. Can `memory_promote` be called from code without interactive preview/confirmation? *(affects ADR-05)*
2. Can promoted memories be updated/deleted? *(affects ADR-06)*
3. Does `run_id` filter search results? *(could simplify ADR-04)*
4. Is `metadata` returned in search hits? *(could simplify ADR-06)*
5. MCP Python SDK connectivity and auth from Kaggle *(affects the benchmark view)*
6. Typical latency of `context_search`, `memory_add`, and KB indexing time per document
