# Flightdeck — Technical Specification (v2)

> **Role of this document:** the exact, buildable details — schemas, signatures, formulas, file formats, prompts structure, run lifecycle, CLI. It is the reference Claude Code implements against.
> - `CONCEPT.md` → why · `PRD.md` → what (FR/NFR IDs) · `ARD.md` → structure & decisions (ADR IDs) · `IMPLEMENTATION_PLAN.md` → order.
> - If this spec and the ARD disagree, **ARD decisions win** and this spec must be updated.
> - Items marked **[VERIFY]** depend on Phase 0 findings in `docs/meko-api-notes.md`.
> - Replaces the v1 SPEC (precedent/entitlement-pipeline design). Do not use v1.

---

## 1. Stack & conventions

| Item | Choice |
|---|---|
| Python | 3.11+, `uv` for env + lockfile |
| Typing / validation | Pydantic v2 for all records and agent I/O; `mypy --strict` on `flightdeck/` |
| LLM | `openai` SDK, any OpenAI-compatible `base_url` (Gemini, Groq, Ollama, vLLM) |
| Meko | Official Python MCP SDK, streamable HTTP, wrapped by `MekoBackend` (ADR-13) |
| Local state | SQLite (`results/<run_id>/state.db`) for the registry, approval queue and claims |
| Logs | JSONL, append-only, one directory per run |
| Stats | `numpy` (bootstrap), `pandas` (aggregation), `matplotlib` (charts → PNG + SVG) |
| CLI | Typer |
| Web | FastAPI + SSE; React + Vite + TypeScript + Tailwind + Recharts |
| Tests | pytest; `-m meko` marks tests needing credentials; `-m llm` marks tests needing an endpoint |
| Lint | ruff, ruff-format, pre-commit |

**Conventions**
- All times: simulated time as **minutes since storm start** (`int`), plus a display string `HH:MM`.
- All IDs: prefixed strings (`T-0001` ticket, `D-007` document, `S-VIE-PARTNER` situation, `F-0003` fix, `C-0002` claim).
- Every result file embeds a `RunMeta` header (section 11.1).
- No randomness without the run's seeded `random.Random(seed)`; never use global `random`.

## 2. Configuration

`flightdeck/config.py` loads `.env` + a YAML run config.

### 2.1 `.env.example`
```
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
LLM_TIMEOUT_S=60
LLM_CACHE=on                 # on|off (must be off for benchmark runs)
MEKO_MCP_URL=
MEKO_API_KEY=
MEKO_OWNER_ROLE=owner        # needed for memory_promote
```

### 2.2 Run config (`bench/configs/default.yaml`)
```yaml
scenario:
  tickets: 40               # min 30 (Theme 2)
  situations: 10            # 8–12
  near_miss_pairs: 2
  change_events: 3
  repeat_share_min: 0.6
agents:
  frontline: 4              # N
  frontline_max_steps: 4
  specialist_max_steps: 8
retrieval:
  k: 5                      # top-k for B1/M search, B2-equivalent budget
  context_token_budget: 2500
approval:
  latency_tickets: 2        # approval available from the 2nd ticket after proposal
concurrency:                # only for mode=concurrent (Phase 5b)
  step_cost_min: 2
  tool_cost_min: 1
  claim_timeout_min: 30
model:
  temperature: 0
  max_tokens: 800
pricing:                    # reference price for "estimated cost", USD per 1M tokens
  input: 0.10
  cached_input: 0.025
  output: 0.40
```

## 3. Scenario generator

### 3.1 Situation catalog
A situation is a **reusable problem class** with preconditions and a time-varying resolution. The generator samples `situations` from a fixed catalog (≥14 templates, so seeds differ), always including `near_miss_pairs` pairs.

```python
class Preconditions(BaseModel):
    origin: str                      # always the hub, e.g. "HUB"
    final_destination: str | None    # e.g. "VIE"
    connection_carrier: str | None   # e.g. "AeroAlpine" (partner) / "SkyCeltic" (non-partner)
    passenger_type: Literal["adult","family_infant","reduced_mobility","unaccompanied_minor"] | None
    onward_mode: Literal["air","rail"] | None
    time_window: tuple[int, int] | None   # minutes since start

class ResolutionSpec(BaseModel):
    rebook_option: str | None        # e.g. "AeroAlpine OS-412 18:40" or "RAIL"
    waiver_code: str | None          # e.g. "RW-MUC-77"
    hotel: str | None                # e.g. "Messe Hotel overflow block"
    meals: bool
    compensation_rule: Literal["none","band"]   # "band" = distance-band table

class Situation(BaseModel):
    key: str                         # "S-VIE-PARTNER"
    title_truth: str
    preconditions: Preconditions
    timeline: list[tuple[int, int | None, ResolutionSpec]]   # (from_min, to_min, resolution)
    evidence_docs: list[str]         # doc IDs whose text contains the answer
    near_miss_of: str | None
```

**Catalog examples** (the generator varies names and codes per seed):

| Key | Preconditions | Resolution (initial) | Change event |
|---|---|---|---|
| S-VIE-PARTNER | dest VIE, connection AeroAlpine | Rebook on partner via interline notice IN-14 | Partner stops accepting at T+270 → rebook next-day own flight + hotel |
| S-VIE-NONPARTNER *(near-miss)* | dest VIE, connection SkyCeltic | No interline; own next-day flight + hotel | — |
| S-MUC-RAIL | dest MUC | Rail waiver RW-MUC-xx, voucher at desk B | Waiver extended to NUE at T+200 |
| S-HOTEL-OVERFLOW | overnight, any | Messe Hotel overflow block, booking ref format | Block full at T+300 → second block |
| S-FAMILY-INFANT | passenger_type family_infant | Priority rebooking queue + meals | — |
| S-PRM | reduced_mobility | Assistance desk + guaranteed seat rules | — |

### 3.2 Documents
```python
class Doc(BaseModel):
    id: str; t: int
    kind: Literal["policy","bulletin","partner_notice"]
    title: str; text: str
```
- **Policy docs** (t=0): 3–4 documents, 800–1500 words each (rebooking policy, care & assistance, compensation table, partner/interline general rules). They include the compensation distance-band table.
- **Bulletins** (every 20–40 sim-min): 6–10 documents, 400–900 words each. Mostly routine (status lists, gate changes, staffing), with the **situation facts embedded mid-text**. Some partially contradict earlier ones.
- **Partner notices**: 2–4 documents with acceptance conditions (carrier, routes, time windows, fare classes).
- **Rule:** each situation's resolution must require information from **≥2 documents** (e.g. the bulletin says "partner acceptance in effect"; the partner notice gives conditions and the flight). Generator assertion: `len(evidence_docs) >= 2`.
- Text comes from Jinja templates in `scenario/templates/` with seeded synonym/order variation. No LLM is used to generate documents (determinism).

### 3.3 Passengers, bookings, tickets
```python
class Passenger(BaseModel): id: str; name: str; type: str; language: Literal["en"] = "en"
class Booking(BaseModel):
    ref: str; passenger_id: str; flight_no: str; origin: str; final_destination: str
    connection_carrier: str | None; onward_mode: str | None; distance_km: int; fare_class: str
class Ticket(BaseModel):
    id: str; t: int; channel: Literal["chat","email"]; passenger_id: str
    booking_ref: str | None          # sometimes missing → agent must look up by name
    text: str
    situation_key_truth: str         # hidden from agents
```
- Ticket text = template-built paraphrase (3–6 variants per situation, seeded mixing). It mentions only what a passenger would know (where they're going, who they connect with, kids, etc.), **never** the resolution.
- Order: timestamps spread over the storm. ≥`repeat_share_min` of tickets have a situation seen earlier. Each near-miss pair appears ≥2 times each.

### 3.4 Ground truth
```python
def truth_for(ticket, scenario) -> GroundTruth
class GroundTruth(BaseModel):
    ticket_id: str; situation_key: str
    resolution: ResolutionSpec            # valid at ticket.t
    compensation_eur: int                 # from rules engine
    valid_rebook_options: list[str]       # all acceptable
    is_repeat: bool                       # situation seen before in this stream
    corrected_after_change: ResolutionSpec | None
```
**Compensation rules engine** (deterministic, simple, documented as a simulation): distance ≤1500 km → €250; ≤3500 → €400; >3500 → €600; €0 if the cause is extraordinary (weather). The storm is weather, so the default is €0 unless the scenario includes an airline-cause flight (optional catalog item).

### 3.5 Output layout
```
data/seed_<N>/
  scenario.json   docs.jsonl   passengers.jsonl   bookings.jsonl   tickets.jsonl   truth.jsonl
  manifest.json   # sha256 of each file + generator version
```

## 4. Tools (deterministic)

All tools are pure functions over the world state at time `t`, are logged, and are identical across setups (FR-12).

| Tool | Signature | Returns |
|---|---|---|
| `booking_lookup` | `(ref: str \| None, passenger_name: str \| None)` | `Booking` or `not_found` |
| `flight_availability` | `(origin: str, destination: str, after_min: int)` | list of `{flight_no, carrier, dep, arr, seats_left}` from the **true** schedule (partner flights appear only if the carrier exists; acceptance rules are in documents, not here) |
| `compensation_rules` | `(distance_km: int, cause_class: str)` | `{amount_eur}` |
| `doc_search` | `(query: str, k: int)` | setup-specific (see 6.1): B0 → disabled (docs are in the prompt); B1/M → `knowledgebase_search` in the agent's datapack |
| `memory_lookup` | `(query: str)` | setup-specific; B0 → not available |

**Seat state:** `flight_availability` decrements `seats_left` when a resolution books a seat (orchestrator applies after `final`). Seat exhaustion makes "best option" change over time; ground truth accounts for it via `valid_rebook_options`.

## 5. Agent runtime

### 5.1 Step schema (Pydantic discriminated union on `action`)
```python
class ToolStep(BaseModel):      action: Literal["tool"]; tool: str; args: dict
class ReuseCheck(BaseModel):    action: Literal["reuse_check"]; fix_id: str
                                decision: Literal["apply","distinguish"]
                                matched_conditions: list[str] = []; mismatch: str | None = None
class FinalStep(BaseModel):     action: Literal["final"]; resolution: ResolutionOut
class EscalateStep(BaseModel):  action: Literal["escalate"]; reason: str; evidence: list[str]
class WaitClaim(BaseModel):     action: Literal["wait_for_claim"]; claim_id: str   # concurrency mode only

class ResolutionOut(BaseModel):
    rebook_option: str | None; waiver_code: str | None; hotel: str | None
    meals: bool; compensation_eur: int
    cited_ids: list[str]           # doc IDs, fact IDs, fix IDs
    fix_id_applied: str | None
```

### 5.2 Loop (per agent invocation)
```
messages = [system(prompt_v), user(ticket_view)]
for step in 1..max_steps:
    ctx = strategy.build_context(agent, ticket, query=last_query_or_ticket_text)   # once at step 1, again after search tools
    out = llm.complete_json(messages + [context_block], StepUnion)
    validate rules:
      - final.fix_id_applied set ⇒ a preceding ReuseCheck(apply, same fix_id) exists, else reject + retry once
      - if ctx contained fix hits and no ReuseCheck happened ⇒ reject final + retry once
    execute tool → append observation
    if final/escalate/wait → return
on budget exhausted: frontline → escalate(reason="budget"); specialist → failed
```
- **Retry policy:** invalid JSON or a rule violation → one retry with the validation error appended. Then fail. Retries are logged with `retry=true`, and their tokens count.
- **Ticket view to the agent:** ticket text, channel, timestamp `HH:MM`, and `booking_ref` if present. **Never** truth fields.

### 5.3 Agents
| Agent | Prompt file | Max steps | Allowed actions |
|---|---|---|---|
| Frontline (×N) | `prompts/frontline.v1.md` | 4 | tool, reuse_check, final, escalate, wait_for_claim* |
| Specialist | `prompts/specialist.v1.md` | 8 | tool, final (+ returns `FixProposal`) |
| Situation | `prompts/situation.v1.md` | 1 | returns `SituationUpdate` |

```python
class FixProposal(BaseModel):
    situation_label: str            # agent's own description
    preconditions: Preconditions    # explicit, checkable
    resolution: ResolutionSpec
    cited_docs: list[str]
    valid_from: int; valid_to: int | None

class SituationUpdate(BaseModel):
    facts: list[FactOut]            # {text, applies_to: Preconditions|None, valid_from}
    changes: list[ChangeOut]        # {description, affects: Preconditions, effective_at}
```
**Situation-key mapping (scoring only):** the scorer maps an agent's `FixProposal.preconditions` to a truth `situation_key` by exact match on the non-null precondition fields. Agents never see keys.

### 5.4 Prompt structure (all agents)
```
# Role            (fixed text per agent)
# Rules           (output JSON only; step protocol; must reuse_check before applying a fix;
#                  outdated/unapproved items do not exist for you; cite sources)
# Tools           (names + arg schemas, generated from code)
# Context         {context}           ← the ONLY part that differs between setups
# Output schema   (generated from Pydantic)
```
Prompts are versioned (`.v1.md`, `.v2.md`). The `prompt_version` is recorded in `RunMeta`. **Never** edit a prompt per setup.

## 6. Context strategies

### 6.1 Behaviour matrix (implements ARD §6)
| | B0 | B1 | M | M-auto |
|---|---|---|---|---|
| Datapacks | none | one per agent: `fd-<run>-fl<i>`, `fd-<run>-spec` | `fd-<run>-shared` | same as M |
| Policy + docs | **full text in context** (all docs with `t ≤ now`) | uploaded to every datapack's KB | uploaded once to KB | same |
| Situation facts | in context as raw docs only (no situation agent output) | situation agent output → `memory_add` in **every** datapack | `memory_add` in shared | same |
| Fix storage | none | specialist's fix → the escalating agent's datapack only + specialist's own | proposal → approval queue → on approve: `memory_add` + `memory_promote` | `memory_add` + `memory_promote` immediately |
| Escalation payload | full ticket + full frontline transcript | ticket + frontline's structured evidence | ticket + frontline's structured evidence | same |
| `build_context` | docs + policies + escalation history, truncated only if over the model limit (logged) | `context_search(k)` in own datapack → hits rendered | `context_search(k)` in shared → **filtered by registry** (drop outdated/unapproved/claims of others) → rendered | same as M, minus the approval filter |
| Change events | change doc appears in context | change doc uploaded | **expiry** (6.3) | expiry |

**Situation agent in B0:** not run. B0 is "the usual way": raw documents only. Its absence is part of B0's design and is documented.

### 6.2 Context block rendering (B1/M)
```
## Situation facts (as of HH:MM)
- [FACT F-12] <text>  (source D-007)
## Known fixes
- [FIX F-0003] Preconditions: dest=VIE; connection=AeroAlpine; window 14:00–16:30
  Resolution: <...>  (approved 14:22, sources D-007, D-009)
## Relevant document excerpts
- [D-009 §3] <chunk>
```
Rendered size is capped at `context_token_budget` (tokenizer of the active model if available, else ~4 chars/token). Truncation order: excerpts → facts → fixes (fixes are dropped last).

### 6.3 Expiry procedure (M, M-auto)
```
on ChangeOut c:
  affected = registry.query(kind in {fact, fix}, status in {approved, active}, preconditions overlap c.affects)
  for item in affected:
     try memory_update(item.meko_id, "[OUTDATED since HH:MM] " + text + replacement_hint)   [VERIFY on promoted]
     except Unsupported: memory_add("[REPLACES <id>] ...") ; registry links old→new
     registry.status = outdated
```
"Overlap" = all non-null fields of `c.affects` match the item's preconditions.

## 7. Meko adapter

### 7.1 `MemoryBackend` → Meko tool mapping
| Method | Meko MCP tool(s) | Notes |
|---|---|---|
| `create()` | `datapack_create(name, conversation_id, description)` | returns `datapack_id`. **Verified:** needs a `conversation_id` from an existing datapack (bootstrap conversation in the account default), then one `conversation_create(datapack_id=…)` per agent/ticket in the new pack |
| `destroy()` | `datapack_delete(datapack_id, conversation_id)` | at teardown; contents are deleted in the background. A user's last datapack can't be deleted |
| `upload_docs(docs)` | `knowledgebase_upload_document(filename, size, content_hash=sha256, content_head_base64)` → multipart POST (`fields` in order, file last) → poll `knowledgebase_document_status(document_key=key)` until `completed` | Poll every 5 s, timeout 300 s. **Verified:** small text doc `indexing → completed` in ≈9 s. Record indexing time per doc |
| `add(text, agent_id, metadata)` | `memory_add(text, conversation_id, agent_id, metadata=json.dumps(...), datapack_id)` | **Verified:** returns `{"results":[{"id","memory","event":"ADD"}]}`; searchable in ≈2 s; `metadata` (a JSON **string**) comes back in hits. `run_id` here is trace-only; the memory is tagged with its `conversation_id` |
| `promote(ids)` | `memory_promote(memory_ids, conversation_id, datapack_id)` | **Verified:** non-interactive, owner/maintainer only, one-way. The memory leaves mem0 for the datapack KB: gone from `memory_search`/`context_search`, **found only by `knowledgebase_search`** (hit has `metadata_filters.source="memory"`, `memory_id`, `agent_id`; our `metadata` is dropped). Listing: `memory_get_all(promoted=True)` |
| `update(id, text, agent_id)` | `memory_update` | `agent_id` must match the writer. **Verified:** works on private memories; promoted ones return `memory_is_promoted` |
| `delete(id, agent_id)` | `memory_delete_by_id` | Same: private ✅, promoted → `memory_is_promoted` |
| `search(query, k)` | `context_search(query, limit=k, force_source="auto")` **+ (M/M-auto) `knowledgebase_search` for promoted fixes** | Use buckets: memory + knowledge_base. Conversations off in benchmark runs. **Verified:** `context_search`'s KB distance cutoff drops promoted memories (distance ≈1.0), so promoted fixes must come from `knowledgebase_search` hits with `source="memory"` — design settled in Phase 4. `memory_search(run_id=<conversation_id>)` filters by conversation; `agent_id` never filters |
| `kb_search(query, k)` | `knowledgebase_search` | used by the `doc_search` tool |
| `log_turn(...)` | `conversation_create` (once per ticket) + `conversation_add_message(input, output, reasoning, plan, metadata)` | Benchmark: **only the final turn per ticket** (ADR-09). Demo: every turn |
| `track_tokens(conv, usage)` | `track_token_usage(conversation_id, name, input_tokens, output_tokens, total_tokens, model)` | Once per LLM call, M/B1 only |
| `put_artifact(path)` | `artifact_put(filename, content_base64, content_type)` | Report upload |

### 7.2 Agent identity
`agent_id` = `"<setup>.<role><i>"`, e.g. `M.fl2`, `B1.spec`. `run_id` = run ID (section 11.1). Writer identity is recorded in the registry so `update`/`delete` use the right `agent_id`.

### 7.3 Errors & limits
- Retries: 3 with exponential backoff (1, 2, 4 s) on network/5xx/429. Then the ticket is marked `meko_error` (counted).
- Quota guard: a per-run counter of searches/adds. The run aborts cleanly (resumable) if a configurable cap is reached.
- Every call → `meko_calls.jsonl`.

### 7.4 `FakeBackend`
Same interface. In-memory lists. `search` = BM25 (`rank_bm25`) over memory texts + doc chunks (chunk size 400 tokens, overlap 50), so development behaviour approximates retrieval without quota. **It must pass the same contract tests** (`tests/contract/test_backend.py`).

## 8. Governance

### 8.1 Registry (SQLite)
```sql
CREATE TABLE registry (
  id TEXT PRIMARY KEY,           -- F-0003 / FACT-12 / C-0002
  meko_id TEXT, datapack_id TEXT, writer_agent TEXT,
  kind TEXT CHECK(kind IN ('fact','fix','claim')),
  preconditions_json TEXT, text TEXT,
  status TEXT CHECK(status IN ('proposed','approved','rejected','outdated','active','released','expired')),
  created_min INT, updated_min INT, replaced_by TEXT
);
CREATE TABLE approval_queue (fix_id TEXT PRIMARY KEY, proposed_min INT, proposed_ticket TEXT,
                             available_after_ticket_idx INT, decision TEXT, decided_min INT);
```

### 8.2 Simulated supervisor (FR-19)
```
approve(fix) iff:
   map(fix.preconditions) == some situation S   (exact non-null match)
   and fix.resolution == S.resolution_at(fix.proposed_min)  (all fields equal; rebook ∈ valid options)
otherwise reject (never edits, never supplies an answer)
decision becomes visible from ticket index proposed_idx + latency_tickets
```

### 8.3 Claims (Phase 5b, M only)
```
on escalate(ticket, preconditions P):
   c = registry.active_claim(overlap P)
   if c: frontline returns wait_for_claim(c.id); ticket parked on c
   else: claim = memory_add("CLAIM: investigating <P> since HH:MM"); registry(kind=claim, status=active)
on fix approved/rejected for P: claim.status=released; parked tickets resume (re-run frontline with the fix now in context)
on now - claim.created > claim_timeout_min: status=expired; parked tickets escalate normally
```

## 9. Orchestrator & simulation

### 9.1 Sequential mode (default, primary results)
```
events = merge(docs by t, tickets by t)            # tie-break: docs before tickets, then by id
for e in events:
   doc    → (B1/M/M-auto) situation agent → strategy.on_document → for change: strategy.on_change
            (B0) strategy.on_document (append raw doc)
   ticket → agent = frontline[ticket_idx % N]
            outcome = agent.handle(...)
            if escalate: spec_outcome = specialist.handle(...); strategy.on_fix_proposed(...)
            apply approvals that became available (approval_queue)
            resolution → responder → telemetry → seat state update
```

### 9.2 Concurrency mode (Phase 5b)
A priority queue of events `(sim_time, event_type_rank, id)`, where event_type_rank: doc=0, approval=1, agent_free=2, ticket=3.
- An agent is busy until `start + steps*step_cost_min + tool_calls*tool_cost_min`.
- Tickets wait in a FIFO if no frontline agent is free. The specialist has its own FIFO.
- LLM calls still execute sequentially in wall-clock time. Only **simulated** time overlaps (ADR-16).

### 9.3 Responder
Jinja template → `reply.txt` per ticket (not scored, shown in the dashboard).

## 10. Scoring & statistics

### 10.1 Per-ticket correctness (FR, PRD §5.7)
```
components = {rebook:0.35, waiver:0.25, hotel:0.15, meals:0.10, compensation:0.15}
applicable = components whose truth field is not None (meals & compensation always applicable)
renormalise weights over applicable
rebook correct iff out.rebook_option ∈ truth.valid_rebook_options
waiver/hotel: exact string match after normalisation (upper, strip, collapse spaces)
compensation: exact int
failed ticket → 0
```

### 10.2 Other metrics
| Metric | Definition |
|---|---|
| Consistency | Over pairs of tickets with the same truth situation within the same validity window: share with identical (rebook_option class, waiver, hotel, meals, compensation). "Rebook class" = carrier + rail/air (not the exact flight, since seats change) |
| Staleness | Tickets with `t ≥ change.effective_at` in an affected situation whose resolution equals the **pre-change** resolution ÷ such tickets |
| Rediscovery count | Per situation: number of specialist investigations + frontline full investigations (≥3 tool calls without reuse) for that truth situation. Report the mean per situation |
| False reuse | `apply` decisions where (fix's mapped situation ≠ ticket truth situation) **or** (fix outdated at ticket t) ÷ all `apply` decisions |
| Missed reuse | Tickets where a correct, valid, approved fix was in the agent's context (logged hits) and the agent did **not** apply it ÷ tickets where such a fix was in context |
| Distinguish accuracy | `distinguish` decisions where the fix truly didn't apply ÷ all `distinguish` decisions |
| First vs repeat | Split by `truth.is_repeat`; compare tokens, steps (LLM + tool calls) and wall-clock ms |
| Cost | Σ(uncached_in × p_in + cached_in × p_cached + out × p_out) / 1e6 |

### 10.3 Statistics (ADR-18)
```
for metric m, setups A,B:
   d_s = m_A(seed s) − m_B(seed s) for each seed s           # paired
   point = mean(d)
   CI = percentile bootstrap over seeds, 10,000 resamples, 95% (2.5, 97.5), rng seeded 0
   effect = mean(d) / std(d, ddof=1)                          # paired Cohen's d_z
   label = "significant" if CI excludes 0 else "no significant difference"
```
Report the **reduction factor** as `mean(tokens_B) / mean(tokens_M)` with a bootstrap CI over seeds.

## 11. Logs & file formats

### 11.1 Run identity
`run_id = f"{setup}-n{N}-s{seed}-{mode}-{short_config_hash}"`
```python
class RunMeta(BaseModel):
    run_id: str; setup: str; seed: int; n_frontline: int; mode: Literal["seq","concurrent"]
    model: str; endpoint_kind: Literal["gemini","groq","ollama","vllm","other"]
    prompt_version: str; config_hash: str; git_commit: str; generator_version: str
    llm_cache: bool; started_at: str; finished_at: str | None
```

### 11.2 Files per run (`results/runs/<run_id>/`)
| File | Line schema |
|---|---|
| `meta.json` | `RunMeta` |
| `calls.jsonl` | `{ts, ticket_id, agent, step, prompt_tokens, cached_prompt_tokens, uncached_prompt_tokens, completion_tokens, latency_ms, model, cache_hit, retry, ok}` |
| `meko_calls.jsonl` | `{ts, tool, latency_ms, n_results, ok, error}` |
| `events.jsonl` | Dashboard event stream (11.3) |
| `decisions.jsonl` | `{ticket_id, agent, outcome: resolution|escalation|failed, resolution, reuse_decisions[], context_hits[{id, kind, status}], timing{llm_ms, meko_ms, tool_ms, other_ms}, sim{arrival, start, resolved}}` |
| `scores.jsonl` | per-ticket scores + flags (false_reuse, missed_reuse, stale) |
| `state.db` | SQLite registry/queue/claims |
| `replies/` | rendered passenger replies |

### 11.3 Event stream (dashboard, SSE)
```json
{"seq": 123, "sim_min": 142, "type": "agent_finished",
 "data": {"agent": "M.fl2", "ticket_id": "T-0017", "tokens": 812, "steps": 2, "outcome": "resolution",
          "fix_applied": "F-0003"}}
```
Types: `doc_arrived`, `facts_written`, `ticket_received`, `agent_started`, `tool_called`, `reuse_check`, `agent_finished`, `escalated`, `fix_proposed`, `fix_approved`, `fix_rejected`, `item_outdated`, `claim_created`, `claim_released`, `ticket_waiting`, `run_finished`.

### 11.4 Aggregates (`results/aggregate/`)
`summary.csv` (one row per run), `paired_stats.csv` (metric, A, B, point, ci_lo, ci_hi, effect, label), `scaling.csv`, charts `*.png|svg`, `REPORT.md`.

## 12. CLI
```
flightdeck data      --seed N [--config path]                 # generate scenario
flightdeck run       --setup {B0,B1,M,M_auto} --seed N --agents N [--mode seq|concurrent] [--tickets K]
flightdeck bench     --matrix bench/configs/main.yaml [--resume]
flightdeck score     --run results/runs/<run_id>
flightdeck report    [--out results/aggregate]
flightdeck oracle    --seed N                                 # oracle agent run (scorer test)
flightdeck meko-spike                                         # Phase 0 checks
flightdeck cleanup   --prefix fd-                             # delete leftover datapacks
```

## 13. Dashboard

### 13.1 API
| Endpoint | Returns |
|---|---|
| `GET /api/runs` | list of `RunMeta` |
| `GET /api/runs/{id}/stream?speed=4` | SSE replay of `events.jsonl`, paced by `sim_min` |
| `GET /api/compare?a=<run>&b=<run>&situation=<key>` | per-agent steps/tokens for that situation in both runs |
| `GET /api/results` | aggregates (summary, paired stats, scaling) |
| `GET /api/decisions/{run}/{ticket}` | decision + context hits + reuse checks + timing |

### 13.2 Screens
1. **Storm Ops**:
   - header (clock, tickets done, cumulative tokens);
   - ticket feed;
   - N+1 agent lanes;
   - shared memory panel (facts / proposed / approved / outdated / claims);
   - approval queue;
   - timeline with change markers;
   - tokens-per-ticket line (selected run vs baseline run).
2. **Compare**: B1 vs M side by side for one situation, showing who investigated, how many steps/tokens, and who reused.
3. **Results**: summary table (with CI columns), scaling chart, first-vs-repeat, reuse correctness, staleness.
4. **Decision drawer**: inputs, cited facts/fixes, reuse check, per-step tokens, and a link to the Meko portal (if available).

## 14. Kaggle benchmark notebook (`bench/kaggle_benchmark.ipynb`)
1. Settings: GPU T4×2, Internet ON, Secrets: `MEKO_API_KEY`, `MEKO_MCP_URL`.
2. `pip install vllm` + the repo (pinned commit).
3. Start vLLM: an OpenAI-compatible server on localhost with the chosen model (4-bit, `--enable-prefix-caching`, `--max-model-len` sized to the context budget, tensor parallel 2 if needed).
4. Smoke test: one call; check that `usage` includes cached tokens (if not, record `cached_prompt_tokens=null`).
5. `flightdeck bench --matrix … --resume` (writes to `/kaggle/working/results`).
6. `flightdeck cleanup --prefix fd-` at the end.
7. Zip `results/` as notebook output.

Sessions are ≤9–12 h. Split the matrix into batches (one setup per session) with `--resume`.

## 15. Tests (minimum set)
| File | Covers |
|---|---|
| `tests/scenario/test_determinism.py` | same seed ⇒ same manifest hashes |
| `tests/scenario/test_resolvable.py` | every situation has ≥2 evidence docs containing the resolution tokens |
| `tests/scoring/test_oracle_null.py` | oracle = 1.0, null ≈ 0 |
| `tests/scoring/test_reuse_metrics.py` | near-miss apply ⇒ false reuse; skipped valid fix ⇒ missed reuse |
| `tests/scoring/test_stats.py` | bootstrap recovers a known difference; zero-difference ⇒ "no significant difference" |
| `tests/runtime/test_step_rules.py` | final citing a fix without apply ⇒ rejected; budget enforcement |
| `tests/context/test_isolation.py` | B1: agent A never sees agent B's items; M: outdated/unapproved never rendered |
| `tests/contract/test_backend.py` | Fake and Meko backends behave the same (Meko marked `-m meko`) |
| `tests/sim/test_concurrency.py` | deterministic event order; claims prevent duplicates; timeout expiry |
| `tests/e2e/test_small_run.py` | 10-ticket scenario through all setups on FakeBackend + recorded LLM responses |
