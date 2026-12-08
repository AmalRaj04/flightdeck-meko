# Flightdeck — Product Requirements Document (v2)

> Companion to `CONCEPT.md` (v2). This document defines **what** must be built and **how we know it is done**. `SPEC.md` will define **how**.
> Meko facts below come from the Meko MCP server reference and docs (docs.mekodata.ai, read Dec 7, 2026). Anything marked **[VERIFY]** must be confirmed in Phase 0 before code depends on it.

---

## 1. Goals

| ID | Goal | Success measure |
|---|---|---|
| G1 | Measure what **sharing** saves | Tokens per ticket for M vs B1 (private memory) vs B0 (no Meko), on identical inputs, ≥10 runs each |
| G2 | Show savings grow with agents | B1→M reduction factor reported at N = 2, 4, 8 frontline agents |
| G3 | Keep quality equal or better | M quality ≥ B1 and B0 (within reported variance); staleness reported for every setup |
| G4 | Never Solve It Twice | First-time vs repeat resolution (tokens, steps, time); count of rediscoveries per fix, per setup |
| G5 | Human-in-the-loop that matters | Fixes become shared only after approval; M vs M-auto shows what approval buys |
| G6 | Reproducible and honest | One command re-runs the benchmark; the methodology states every caveat (e.g. Meko-side tokens) |
| G7 | Demo-ready | Video under 5 minutes, driven by a replay of a recorded run |
| G8 | Reuse must be **correct**, not just cheap | False-reuse rate (wrong or outdated fix applied) and missed-reuse rate reported per setup; M's token savings are only claimed alongside its false-reuse rate |
| G9 | Statistically defensible results | Paired per-seed comparisons with bootstrap 95% confidence intervals and effect sizes; no claim made from means alone |
| G10 | Honest cost accounting | Cached vs uncached input tokens, Meko-side calls, and the latency split (LLM / Meko / tools) reported for every setup |
| G11 *(stretch, gated)* | Shared memory also prevents **simultaneous** duplicate work | In concurrency mode: count of duplicate in-flight investigations and simulated passenger wait time, M vs B1 |

## 2. Users

- **In the story:** airline disruption-desk operations — frontline AI agents, a specialist, a human supervisor.
- **Real audience:** hackathon judges (Yugabyte engineers). They must grasp the problem in 10 seconds and trust the numbers.
- **Secondary:** developers who want a reusable method for measuring shared-memory value.

## 3. Meko capability map (from docs)

| Need | Meko tool / feature (documented) | Notes |
|---|---|---|
| Unified search before solving | `context_search` (memory, knowledge base and conversation buckets in parallel; `force_source` optional) | Main retrieval call for agents |
| Store a fact or fix verbatim | `memory_add` (`text`, `agent_id`, `run_id`, `metadata`, `conversation_id`) | Stores text as written; **no duplicate check** |
| Search memory | `memory_search` (`query`, `limit`, `run_id`, …) | Returns the user's private memories plus memories promoted to the datapack. **`agent_id` does not filter** |
| Share an approved fix | `memory_promote` | Moves memories to the datapack's shared layer / Collective Memory. **One-way.** Owner/maintainer only. Preview + confirmation required **[VERIFY programmatic use]** |
| Update / expire | `memory_update`, `memory_delete_by_id` | `agent_id` must match the writer. Deletion works only for memories created on or after Sep 9, 2026 |
| Reset between runs | `memory_delete_all` (by `agent_id`, `run_id`); `datapack_create` / `datapack_delete` | A fresh datapack per run is the cleanest isolation |
| Knowledge base | `knowledgebase_upload_document` (presigned URL), `knowledgebase_document_status`, `knowledgebase_search` | Indexing is **asynchronous**: new documents are not searchable instantly |
| Conversations | `conversation_create`, `conversation_add_message` (`input`, `output`, `reasoning`, `plan`, `metadata`) | Adding a message **triggers async LLM fact extraction on Meko's side** |
| Token tracking | `track_token_usage` (`conversation_id`, `input_tokens`, `output_tokens`, `total_tokens`, `model`, `name`) | Records usage against a conversation trace |
| Traces | Captured automatically; viewed in the portal | **No documented read API.** Our own call log is the analysis source; the portal is visual proof |
| Artifacts | `artifact_put` / `artifact_get` | Free-tier artifacts expire after 30 days without access |
| Self-learning (optional) | `selflearning_shortfalls`, `selflearning_query_log` | Shows weak searches. P2 only |

### Free-tier limits (documented) and what they mean for us

| Free tier | Limit | Impact |
|---|---|---|
| Conversation turns | 1,000 | Logging every agent turn of every run would exceed this |
| Memory adds | 10,000 | Probably enough |
| Searches (each type) | 1,000 | **The full benchmark needs several thousand.** Request credits early |
| Datapacks | 10 | B1 needs one datapack per agent (up to 8 at N=8), so create/delete per run, sequentially |
| Storage | 100 MB, 5 MB per file | Fine |

**Requirement:** request extra Meko credits on Discord **before Phase 5**. The PRD includes a reduced-volume fallback (section 9).

## 4. Scope

### 4.1 Must have (P0)
- **Crisis scenario generator** (seeded, deterministic). Produces:
  - true structured crisis state that changes over time;
  - free-text ops bulletins and partner notices rendered from that state;
  - passengers, bookings and tickets;
  - per-ticket ground truth.
- **Agents:** N frontline agents, a situation agent, a specialist agent. Plus a simulated human supervisor for benchmark runs and an interactive supervisor for the demo.
- **Deterministic tools:** booking lookup, flight availability, compensation rules (simple table).
- **Three setups:** B0 (no Meko), B1 (private memory), M (shared memory). Plus **M-auto** (no approval gate).
- **Shared memory with three things only:** situation facts, approved fixes, expiry.
- **Token and call logging** for every LLM call in every setup; `track_token_usage` in Meko setups.
- **Objective scoring:** correctness, consistency and staleness, computed by code.
- **Reuse applicability check** (apply-or-distinguish) on every retrieved fix, plus **false-reuse and missed-reuse metrics** (section 5.9).
- **Statistical analysis:** paired per-seed deltas, bootstrap 95% CIs, effect sizes (section 5.10).
- **Cost accounting:** cached/uncached input tokens, Meko call counts, and the latency split (section 5.10).
- **Benchmark runner:** 10 seeds × setups at N=4; plus N ∈ {2, 4, 8} for scaling.
- **Report generator:** results table, scaling chart, first-vs-repeat chart, methodology note.
- **Storm Ops dashboard** with **replay mode** (the primary demo path) and a results screen.
- **Kaggle notebook:** serves one open model via an OpenAI-compatible API and runs the benchmark.
- **README** with setup, reproduction steps and results.

### 4.2 Should have (P1)
- **Concurrency mode with in-flight deduplication** (section 5.11). It is **gated**: build it only if the Phase 5 pilot passes by Dec 28 and the schedule holds.
- Live mode in the dashboard (Gemini Flash-Lite or Groq), with approve/reject buttons for the human supervisor.
- The human supervisor approving through Claude Desktop connected to the same datapack (demonstration only).
- A trace panel in the dashboard per resolution: cited facts and fixes, tokens per turn, plus a link to the Meko portal.

### 4.3 Could have (P2)
- B0 variant with summary handoffs (a "competent no-Meko" baseline).
- Self-learning shortfall view: "what agents couldn't find".
- A second language for some passenger messages.

### 4.4 Out of scope
- Real airline data or integrations, payments, real personal data.
- Legal accuracy beyond the documented simple compensation table (EU261-inspired simulation, not legal advice).
- Model fine-tuning or model comparisons.

## 5. Functional requirements

### 5.1 Scenario generator & ground truth
- **FR-1** From a seed, generate a crisis timeline at a fictional hub (~6 hours of simulated time). It includes:
  - cancelled flights;
  - **8–12 distinct "situations"** that need a non-obvious resolution (e.g. Vienna connections → partner airline under an interline notice; Munich-bound → rail waiver with voucher code; hotel overflow block; families with infants → priority rebooking rule; onward train connections; special assistance).
- **FR-2** Each situation's correct resolution is **only discoverable from free-text documents** (bulletins, partner notices, policy pages). It is never given in structured form to agents.
- **FR-3** The timeline includes **2–3 change events** that alter or expire a resolution (e.g. the partner stops accepting at 16:30; the rail waiver is extended to another city; a hotel block is full).
- **FR-4** Bulletins are realistic and verbose (long, partly repetitive, sometimes contradicting earlier ones), rendered from templates with seeded variation.
- **FR-5** Generate ~40 tickets per scenario (configurable; minimum 30). Passengers describe their situation in their own words. **≥60% of tickets fall into a situation already seen earlier in the stream** (repeats).
- **FR-6** Ground truth per ticket = the correct resolution **given the crisis state at that ticket's timestamp**.
- **FR-7** Same seed ⇒ identical scenario, documents, tickets and ground truth (tested by hash).

### 5.2 Agents & orchestration
- **FR-8** The orchestrator is **deterministic code**, not an LLM router. It assigns tickets to frontline agents round-robin in timestamp order, so the same assignment applies in every setup.
- **FR-9** **Frontline agent** flow per ticket:
  1. Understand the passenger's situation.
  2. Search for an applicable fact/fix (setup-dependent, see 5.3).
  3. **Applicability check:** for any retrieved fix, decide `apply` or `distinguish` (section 5.9).
  4. If a fix applies and the agent is confident → produce a structured resolution.
  5. Otherwise → escalate to the specialist.
  - Bounded to a configurable maximum number of LLM steps.
- **FR-10** **Specialist agent:** investigates an escalated case through multi-step document search and tool calls (bounded steps), returns a resolution, and **proposes a fix** (a reusable rule for this situation).
- **FR-11** **Situation agent:** on each new bulletin or notice, extracts structured situation facts and change events. In Meko setups it writes them with `memory_add`, so they are searchable immediately, unlike documents that wait for knowledge-base indexing.
- **FR-12** **Structured resolution schema:** rebooking option, waiver/voucher code, hotel arrangement, meals, compensation (from the rules tool), the cited fact/fix IDs, and an escalation flag. Validated by schema. One retry; then the ticket is marked failed.
- **FR-13** The passenger reply is rendered from a template. No LLM.

### 5.3 Setups (identical inputs, model, temperature 0, prompts; only context handling differs)
- **FR-14 B0 — no Meko ("the usual way").**
  - Agents receive all bulletins/notices received so far plus the policy documents in the prompt.
  - Escalations pass the full ticket conversation and frontline reasoning to the specialist.
  - No memory across tickets.
- **FR-15 B1 — private memory.**
  - **One Meko datapack per agent** (frontline agents and specialist), each with the same knowledge base and situation facts.
  - Each agent stores and reuses **only its own** resolved fixes.
  - Specialist answers go back to the escalating agent only.
  - No sharing between agents.
- **FR-16 M — shared memory.**
  - One shared datapack.
  - Situation facts are shared as soon as they are written.
  - Proposed fixes go to an **approval queue**. On approval they are written and **promoted** (`memory_add` + `memory_promote`) so every agent can reuse them.
  - Rejected proposals are discarded.
- **FR-17 M-auto.** Identical to M, but proposed fixes are written and shared immediately without approval.
- **FR-18** The isolation mechanism for B1 must guarantee that agents cannot retrieve each other's memories. Because `memory_search` returns all of the user's private memories regardless of `agent_id`, **separate datapacks per agent** is the default. A `run_id`-based alternative may be used only if verified to filter search results **[VERIFY]**.

### 5.4 Approval (human-in-the-loop)
- **FR-19** **Simulated supervisor (benchmark):**
  - May only **approve or reject** a proposed fix. It never edits it or supplies an answer.
  - Approves iff the proposal matches the scenario's true resolution for that situation at that time.
  - Approval latency is configurable (default: available from the 2nd ticket after the proposal).
  - Approval count is reported as human effort.
- **FR-20** **Interactive supervisor (demo, P1):** approve/reject buttons in the dashboard call the same functions.
- **FR-21** Approval = `memory_promote` in M. Because promotion is one-way, expiry must not rely on un-promoting (see 5.5).

### 5.5 Expiry
- **FR-22** When the situation agent detects a change event, the system finds affected situation facts and fixes through a **local registry** (situation key → Meko memory IDs, status, version). It then marks them outdated in Meko via `memory_update` (text prefixed `[OUTDATED since HH:MM]` plus the replacement, if known) or `memory_delete_by_id` **[VERIFY which works on promoted memories]**.
- **FR-23** Agents must treat outdated items as non-applicable (prompt rule + client-side filtering by registry status).
- **FR-24** Baselines receive the same change bulletins the usual way: B0 in its prompt, B1 through each agent's own datapack. **No expiry mechanism is added to baselines.** Staleness is measured as-is.

### 5.6 Measurement
- **FR-25** Every LLM call is logged in every setup: run, setup, seed, N, ticket, agent, step, prompt tokens, completion tokens, latency, model, success.
- **FR-26** Every Meko call is logged in Meko setups: tool, latency, result count. Usage is also reported to Meko with `track_token_usage` per conversation.
- **FR-27** **Meko-side tokens:** `conversation_add_message` triggers Meko-side fact extraction that our logs cannot see. Minimize conversation logging in benchmark runs (one conversation per ticket, final turn only), record how many were made, and state the limitation in the methodology. Prefer `memory_add` (verbatim storage) for facts and fixes.
- **FR-28** **Metrics** (per run and mean ± std over seeds):
  - total tokens, tokens per ticket, LLM calls, Meko calls;
  - latency per ticket (p50/p95);
  - estimated cost (configurable reference price table);
  - quality: correctness, consistency, staleness;
  - escalations; approvals (human effort); failures.
- **FR-29** **Theme 2 metrics:** first-time vs repeat tickets (tokens, steps, time); **rediscovery count** = number of independent investigations of the same situation, per setup.
- **FR-30** **Scaling:** the B1→M and B0→M reduction factors at N = 2, 4, 8.
- **FR-31** **Report:** `results/REPORT.md` with tables, charts and methodology, also stored as a Meko artifact (`artifact_put`).

### 5.7 Quality scoring (by code, no LLM judge)

**Correctness**, per ticket (0–1) against ground truth at the ticket's time:

| Component | Weight |
|---|---|
| Rebooking option | 0.35 |
| Waiver/voucher code | 0.25 |
| Hotel arrangement | 0.15 |
| Meals | 0.10 |
| Compensation | 0.15 |

Components that don't apply to a ticket have their weight redistributed evenly; a failed ticket scores 0.

**Consistency:** the share of same-situation, same-time-window ticket pairs that received identical resolutions.

**Staleness:** the share of tickets after a change event whose resolution used the outdated rule.

### 5.9 Reuse correctness (core technical depth)
- **FR-37 Applicability check.** When an agent's context contains a stored fix (B1: its own; M: shared approved), the agent must output an explicit decision before resolving:
  - `{"decision": "apply", "fix_id": "...", "matched_conditions": [...]}`, where the matched conditions are the fix's preconditions checked against the passenger's details (route, connection, time, passenger type); or
  - `{"decision": "distinguish", "fix_id": "...", "mismatch": "..."}` → the agent continues investigating or escalates.
- **FR-38** Every stored fix records its **preconditions** explicitly (written by the specialist, verified at approval), so the check is against stated conditions, not vibes.
- **FR-39 Metrics:**
  - **False-reuse rate:** applied fixes whose situation ≠ the ticket's true situation, or that were outdated at the ticket's time.
  - **Missed-reuse rate:** tickets where an applicable approved fix existed and was retrieved, but the agent re-investigated or escalated anyway.
  - **Distinguish accuracy:** the share of `distinguish` decisions that were correct.
- **FR-40** The scenario must include **near-miss situations**: superficially similar cases that need a different resolution (e.g. Vienna connection on partner AeroAlpine vs on a non-partner airline). These make wrong reuse possible and measurable.

### 5.10 Statistics and cost accounting
- **FR-41** For each metric, compute **paired differences per seed** (M − B1, M − B0, B1 − B0), with **bootstrap 95% confidence intervals** (10,000 resamples) and an effect size. Report "no significant difference" honestly where the CI crosses zero.
- **FR-42 Token accounting** per call:
  - `prompt_tokens`;
  - `cached_prompt_tokens` (when the provider/vLLM reports it);
  - `uncached_prompt_tokens`;
  - `completion_tokens`.
  Results tables show both "all input tokens" and "uncached input tokens".
- **FR-43 Meko accounting:** count of each Meko tool call per run; the number of `conversation_add_message` calls (as a proxy for Meko-side extraction); `memory_add` count.
- **FR-44 Latency split** per ticket: LLM time, Meko time, tool time, other. Reported as p50/p95, with the caveat that baselines make no Meko calls.

### 5.11 Concurrency mode with in-flight deduplication (P1, gated)
- **FR-45 Discrete-event simulation.** Tickets arrive at their timestamps. Each agent is busy for a simulated duration derived from its steps (e.g. a fixed cost per LLM step and per tool call). Agents work **in parallel in simulated time**. Execution stays deterministic: events are processed in simulated-time order with fixed tie-breaking.
- **FR-46 Claims (M only).** When the specialist starts investigating a situation, it writes a **claim** to shared memory: "situation K under investigation, started HH:MM". A frontline agent that finds an active claim for its situation **waits** for the result instead of escalating a duplicate. Claims expire when the fix is approved or rejected, or after a timeout.
- **FR-47** Baselines and B1 have no claims. Duplicate investigations happen naturally.
- **FR-48 Metrics:**
  - duplicate in-flight investigations per situation;
  - specialist workload;
  - **simulated passenger wait time** (arrival → resolution), p50/p95;
  - tokens per ticket in concurrency mode.
- **FR-49** Concurrency mode is a **separate run group** (main N=4, 10 seeds if budget allows; otherwise 5). Sequential-mode results remain the primary table.

### 5.8 Dashboard
- **FR-32 Storm Ops screen:**
  - live/replay ticket feed and agent lanes (N frontline + specialist);
  - shared memory panel (facts / proposed / approved / outdated fixes);
  - approval queue;
  - event timeline with change events;
  - tokens-per-ticket line for M vs a chosen baseline.
- **FR-33 Replay mode:** plays a recorded run from its logs at adjustable speed.
- **FR-34 Comparison view:** the same situation handled in B1 vs M side by side (steps and tokens per agent). This is the "rediscovery vs reuse" demo moment.
- **FR-35 Results screen:** baseline table, scaling chart, first-vs-repeat chart, quality and staleness.
- **FR-36 (P1)** Trace panel per resolution, with a link to the Meko portal.

## 6. Non-functional requirements
- **NFR-1 Zero spend.**
  - Development and live demo: Gemini Flash-Lite / Groq free tiers. Optionally a local 7–9B model via Ollama on a borrowed RTX 5050 laptop (8 GB VRAM) for unlimited development and pilot runs.
  - Benchmark: one open model (~14B class, 4-bit) on Kaggle GPU (2× T4). Fallback: an 8B model on the RTX 5050 laptop, stated in the methodology.
  - Meko: free tier plus requested credits.
- **NFR-2 Provider-agnostic.** Any OpenAI-compatible endpoint via config.
- **NFR-3 Fairness.** All benchmark numbers come from one model and config, with identical inputs, prompts and ticket assignment. Model, prompt version and config hash are recorded in every result file.
- **NFR-4 Resilience.** Rate-limit aware with backoff. Runs resume from the last completed ticket. Datapacks are cleaned up after runs (free-tier cap of 10).
- **NFR-5 Secrets.** Only via env / Kaggle Secrets. `.env` is git-ignored.
- **NFR-6 Quality.** Typed Python. Tests for the generator's determinism, ground truth, scoring and the setup isolation rules.
- **NFR-7 Honesty.** The methodology states:
  - Meko-side token handling;
  - latency caveats (Meko network calls exist only in B1 and M);
  - knowledge-indexing delay;
  - the simulated approver's rules;
  - the synthetic data.

## 7. Benchmark protocol (acceptance-critical)
1. Fix the model, temperature 0, max tokens, step limits and prompt version. Record them all.
2. Seeds: **10 scenarios**. The same seeds, tickets and assignments in every setup.
3. Main runs: setups **B0, B1, M, M-auto** at **N = 4**.
4. Scaling runs: **B1 and M** at **N = 2 and 8** (N = 4 is reused from the main runs). Seed count may be reduced to 5 if the Meko budget requires it; state this if so.
5. Before each (setup, seed, N) run, reset state:
   - fresh datapack(s);
   - knowledge base uploaded and **indexing confirmed complete**;
   - empty memories.
6. Run tickets in timestamp order. Bulletins and change events are injected at their timestamps.
7. Score every ticket by code, including false/missed reuse. Aggregate with paired bootstrap CIs. Generate the report.
7b. *(If built)* Concurrency mode: B1 and M at N=4, with the same seeds, as a separate run group.
8. A single command reproduces everything, given an LLM endpoint and Meko credentials.

## 8. Acceptance criteria (definition of done)
- [ ] Phase 0: `docs/meko-api-notes.md` confirms the tool schemas, promotion from code, expiry on promoted memories, and the B1 isolation method. Reviewed by the human.
- [ ] `flightdeck data --seed 1` generates a deterministic scenario with ground truth. Tests pass.
- [ ] One scenario runs end to end in B0, B1, M and M-auto (Gemini Flash-Lite), with logs and scores.
- [ ] M shows situation facts, an approved and promoted fix reused by another agent, and an expired fix, all visible in the Meko portal along with token usage.
- [ ] Applicability check works: a near-miss ticket is correctly `distinguish`ed in a test run, and false/missed-reuse metrics appear in the report.
- [ ] A pilot (2 seeds × 4 setups) produces `REPORT.md` with CIs, cached/uncached tokens and the latency split.
- [ ] *(If built)* Concurrency mode shows claims preventing at least one duplicate investigation in a logged run.
- [ ] The full benchmark (section 7) completes, and the report includes the scaling chart.
- [ ] The dashboard replays a recorded run and shows the B1-vs-M comparison.
- [ ] The README lets a stranger reproduce the results.
- [ ] Demo video under 5 minutes; repo public; submitted by Jan 16.

## 9. Usage budget & fallback

**Estimate for the full plan** (per ticket in Meko setups: ~2–3 searches; ~40 tickets per run):

| Runs | Approx. searches |
|---|---|
| Main: 10 seeds × 3 Meko setups (B1, M, M-auto) | ~3,000 |
| Scaling: 10 seeds × 2 setups × 2 extra N values | ~4,000 |
| **Total** | **~7,000 searches** (vs 1,000 per type on free) |

**Plan A:** request credits on Discord now. Explain that it's a ContextCon Theme 8 benchmark.

**Plan B (fallback), applied in this order:**
1. Scaling runs at 5 seeds.
2. 30 tickets per scenario.
3. Drop M-auto from the scaling runs.
4. Spread runs across the monthly reset if the limits are monthly **[VERIFY whether limits are monthly]**.

**Plan C:** if still short, run B1 through the same retrieval code against a local index. Report this transparently as "private memory, local". Not preferred, since it weakens the "only sharing differs" claim.

## 10. Milestones (today: Dec 7, 2026 · deadline: Jan 17, 2027 11:59 PM PT = Jan 18, 1:29 PM IST)

| Week | Dates | Deliverable |
|---|---|---|
*(Detailed phases and exit gates are in `IMPLEMENTATION_PLAN.md`.)*

| Window | Dates | Deliverable |
|---|---|---|
| A | Dec 8–10 | Phase 0 Meko verification; credit request; repo skeleton; LLM client |
| B | Dec 11–20 | Scenario (incl. near-miss situations) + ground truth + scorer; tools; agents; B0; calibration |
| C | Dec 21–28 | M (facts, applicability check, approval + promotion, expiry); B1; M-auto; stats & cost accounting; **pilot gate** |
| D | Dec 29–Jan 1 | *(Gated)* Concurrency mode with claims |
| E | Dec 30–Jan 6 | Kaggle benchmark: main + scaling (+ concurrency group if built) |
| F | Jan 5–10 | Dashboard (replay, comparison, results) |
| G | Jan 11–16 | README, methodology, video, **submit Jan 16** |

## 11. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Meko free-tier search limit (1,000) blocks the benchmark | Request credits now; fallback plan in section 9 |
| `memory_promote` needs interactive confirmation and can't be called from code | Phase 0 test. Fallback: an explicit `shared` datapack the agents read, written only after approval |
| Promoted memories can't be updated or deleted (expiry breaks) | Phase 0 test. Fallback: write a superseding memory marked `[REPLACES <id>]` and filter client-side via the registry |
| Knowledge indexing delay makes new bulletins unsearchable | The situation agent writes facts with `memory_add` (immediate). Measure and report indexing delay |
| Meko-side extraction tokens are invisible | Minimize conversation messages in benchmark runs; disclose |
| Synthetic documents too easy (keyword matching solves everything) | Situations need cross-document reasoning; paraphrased passenger messages; pilot-test difficulty |
| Small open model can't follow multi-step investigation | Pick the model by pilot test; bound steps; consider a 14B-class model on Kaggle if VRAM allows |
| Solo scope | Cut order: P2 → P1 live mode → concurrency mode → M-auto in scaling → scaling at N=8. **Never cut:** B1, approval, expiry, applicability check, objective scoring, CIs |
| Applicability check adds tokens to M | It is part of M's real cost and is counted. Report it separately so its overhead is visible |
| Concurrency mode breaks determinism | Discrete-event simulation in simulated time with fixed tie-breaking; no real threads in benchmark runs |

## 12. Open questions for Discord / Phase 0
1. Can `memory_promote` be called programmatically from an agent/API client (no interactive preview)?
2. Can promoted memories be updated or deleted? By whom?
3. Does `run_id` filter `memory_search` / `context_search` results?
4. Are free-tier limits monthly or lifetime? Can we get extra credits for a benchmark?
5. Does `track_token_usage` or the portal show Meko-side extraction tokens?
6. Is `metadata` returned in search results, and can searches filter by it?
