# Flightdeck — Implementation Plan

> How to build Flightdeck **phase by phase** with Claude Code, solo, by **Jan 16, 2027** (1 day before the deadline).
> Read with `CONCEPT.md`, `PRD.md` and `ARD.md`. This file decides **order, scope per session, and exit gates**.

---

## 1. Principles (why this order)

1. **Verify before you build.** Meko facts decide the design (promotion, isolation, limits). Phase 0 is a spike, not a feature.
2. **Deterministic core first.** The scenario, ground truth and scorer contain no LLM, so they can be tested to 100%. If the scorer is wrong, every number is wrong.
3. **Thin vertical slice, then widen.** Get one ticket going end to end through one agent in B0 before adding agents, setups or Meko.
4. **Fake first, real second.** Build against `FakeBackend` and the cached LLM. Hit real Meko and the real LLM only at integration checkpoints. This protects the free-tier quotas.
5. **Measure early.** Logging and scoring exist from Phase 2. Every phase ends with numbers, not just code.
6. **Test the hypothesis before scaling.** A small pilot must show a sensible B1-vs-M difference before spending quota on the full benchmark. If it doesn't, fix the scenario design, not the numbers.
7. **Demo last, but record early.** The dashboard only replays logs, so it can be built after the benchmark without risk.
8. **One phase per Claude Code session (or a few).** Clear context between phases. Each phase has a starter prompt and an exit gate you check yourself.

## 2. Phase overview

| Phase | Name | Target dates | Est. days | Uses real Meko? | Uses real LLM? |
|---|---|---|---|---|---|
| 0 | Setup & Meko spike | Dec 8–10 | 2–3 | **Yes** (small) | Yes (1–2 calls) |
| 1 | Scenario, ground truth, scorer | Dec 11–14 | 3–4 | No | No |
| 2 | Vertical slice: one frontline agent, B0 | Dec 15–17 | 2–3 | No | Yes (cached) |
| 3 | Full agent roster in B0 + difficulty calibration | Dec 18–20 | 2–3 | No | Yes (cached) |
| 4 | Shared memory (M): facts, **applicability check**, approval, expiry | Dec 21–24 | 3–4 | Fake → **real check** | Yes (cached) |
| 5 | B1 + M-auto + metrics, **stats & cost accounting** + pilot | Dec 25–28 | 3–4 | **Yes** | Yes |
| 5b | *(Gated stretch)* Concurrency mode + claims | Dec 29–Jan 1 | 3 | Fake → real check | Yes (cached) |
| 6 | Kaggle benchmark (full + scaling + concurrency group) | Dec 30–Jan 5 | 5–7 | **Yes** | Kaggle model |
| 7 | Dashboard (replay, comparison, results) | Jan 5–10 | 4–6 | No (reads logs) | No |
| 8 | Docs, demo recording, submission | Jan 11–16 | 4–6 | Portal screenshots | Optional live |

Buffer: phases 6 and 7 overlap if needed (the dashboard can start while benchmark runs execute on Kaggle). **Phase 5b runs only if the Phase 5 pilot gate passes by Dec 28.** Otherwise skip straight to Phase 6.

**Where the technical depth lives:**

| Depth item | Phase | Status |
|---|---|---|
| Reuse correctness (applicability check, near-miss situations, false/missed reuse) | 1 (near-misses), 4 (check), 5 (metrics) | Core, never cut |
| Statistical rigor (paired bootstrap CIs, effect sizes) | 5 | Core, never cut |
| Honest cost accounting (cached/uncached tokens, Meko calls, latency split) | 2 (logging), 5 (report) | Core, never cut |
| Concurrency with in-flight dedup (claims) | 5b | Gated stretch |

## 3. How to run each phase with Claude Code

**Before every phase:**
- Start a **fresh Claude Code session** (`/clear`) so the context is clean.
- Give it **only** the documents and sections listed for that phase, not everything. **Always add the matching `SPEC.md` sections** (exact schemas and formats):

| Phase | SPEC sections |
|---|---|
| 0 | §1, §2, §7.1, §12 |
| 1 | §3, §10.1–10.2, §11.1, §15 |
| 2 | §4, §5, §9.1, §9.3, §11 |
| 3 | §5.3, §6.1 (B0), §9.1 |
| 4 | §6, §7, §8.1–8.2 |
| 5 | §6.1 (B1, M-auto), §10, §11.4 |
| 5b | §8.3, §9.2 |
| 6 | §14 |
| 7 | §11.3, §13 |
- Paste the **starter prompt** from this plan.
- Ask it to **plan first, then wait** for your OK before writing code.

**After every phase:**
- Run the exit-gate checks **yourself**.
- Commit and tag: `git tag phase-N`.
- Write 3–5 lines in `docs/PROGRESS.md`: what was built, what changed, open issues.
- If an exit gate fails, **do not start the next phase**.

**Claude Pro usage:** keep sessions focused. If you hit usage limits mid-phase, the plan-first habit means you can resume from the written plan.

---

## Phase 0 — Setup & Meko spike

**Goal:** turn every Meko assumption into a verified fact, and set up the skeleton.

**Give Claude Code:** `ARD.md` §4, §9, §11, §14 · `PRD.md` §3 and §12.

**Tasks**
1. Repo skeleton (ARD §13), `uv` project, `.env.example`, `.gitignore`, pre-commit (ruff, mypy), pytest.
2. `llm/client.py` (minimal): OpenAI-compatible JSON call to Gemini Flash-Lite with usage capture.
3. Meko spike script `scripts/meko_spike.py`. Using the Python MCP SDK, call `tools/list`, then test each item and **record results** in `docs/meko-api-notes.md`:
   - `datapack_create` / `datapack_delete` from code;
   - `memory_add` with `metadata` → is metadata returned by `memory_search` / `context_search`?
   - does `run_id` filter search results?
   - `memory_promote` from code: does it need interactive confirmation?
   - `memory_update` / `memory_delete_by_id` on a **promoted** memory;
   - `knowledgebase_upload_document` → time until `completed`; then `knowledgebase_search`;
   - `track_token_usage` and `conversation_add_message`: what appears in the portal trace;
   - latency of `context_search`, `memory_add`.
4. Post your Discord questions (PRD §12) and **request extra credits**.

**Deliverables:** skeleton repo; `docs/meko-api-notes.md` with ✅/❌ per item and the exact schemas.

**Exit gate (you check)**
- [ ] One Gemini call logged with real token counts.
- [ ] `meko-api-notes.md` answers all 6 open questions from ARD §14.
- [ ] Decision noted for ADR-04/05/06 if any assumption failed (use the fallbacks in PRD §11).

**Starter prompt**
> Read the attached ARD/PRD sections. We are doing **Phase 0 only**: repo skeleton, minimal LLM client, and a Meko spike script that verifies the items in Phase 0 of IMPLEMENTATION_PLAN.md and writes findings to docs/meko-api-notes.md. Do not build agents or scenarios. Show me your plan first and wait for my OK.

---

## Phase 1 — Scenario, ground truth, scorer (no LLM)

**Goal:** a deterministic crisis world, plus a scorer you can trust 100%.

**Give Claude Code:** `PRD.md` §5.1, §5.7 · `ARD.md` §3 (C1–C3, C12), §8, §12.

**Tasks**
1. Data model (Pydantic) per ARD §8.
2. Scenario generator:
   - 8–12 situations, each with a resolution timeline **and explicit preconditions**;
   - **2–3 near-miss situation pairs** (look similar, need a different resolution, e.g. a partner vs non-partner connecting carrier);
   - 2–3 change events;
   - verbose bulletins, partner notices and policy documents from templates with seeded variation;
   - ~40 tickets with ≥60% repeats; paraphrased passenger text.
3. Ground-truth engine: resolution at a ticket's timestamp.
4. World simulator: clock, document injection, seat/hotel availability.
5. Scorer: correctness, consistency, staleness, rediscovery count, **false-reuse and missed-reuse** (from logs, using the truth situation key per ticket).
6. **Oracle agent** (reads truth) and **null agent** (empty answers), used only to test the scorer.
7. CLI: `flightdeck data --seed N`, `flightdeck score --run <dir>`.

**Exit gate**
- [ ] Same seed ⇒ identical hash (test).
- [ ] Oracle scores 1.0; null agent scores ≈ 0; consistency/staleness unit tests pass.
- [ ] Reuse scorer tests: applying a near-miss fix is counted as false reuse; skipping an applicable fix is counted as missed reuse.
- [ ] **You read 3 generated bulletins and 10 tickets.** They feel realistic, and each situation's answer is findable **only** by reading the documents.

**Starter prompt**
> Phase 1 only: scenario generator, ground truth, world simulator and scorer, as specified in the attached sections. No LLM calls, no Meko. Include the oracle and null agents for scorer tests. Plan first, wait for OK.

---

## Phase 2 — Vertical slice: one frontline agent in B0

**Goal:** one ticket end to end with a real LLM, fully logged and scored.

**Give Claude Code:** `ARD.md` §4 (LLMClient, Agent, ContextStrategy), §5, §6 (B0 column), §11 (ADR-01/02/03/10) · `PRD.md` §5.2 (FR-8, 9, 12, 13).

**Tasks**
1. LLM client: JSON step protocol, Pydantic validation, 1 retry, **response cache** (on by default in dev), call logging with **cached/uncached prompt tokens** (when the provider reports them) and per-ticket latency split (LLM / tools / other).
2. Tools: `booking_lookup`, `flight_availability`, `compensation_rules`, `doc_search` (B0 backend = documents in the prompt).
3. Agent runtime (bounded step loop) + frontline agent + prompt v1.
4. `ContextStrategy` interface + **B0** implementation.
5. Orchestrator (single agent for now) + responder template + telemetry (JSONL).
6. `flightdeck run --setup B0 --seed 1 --agents 1 --tickets 10`.

**Exit gate**
- [ ] 10 tickets run; `calls.jsonl` has tokens for every call; resolutions are scored.
- [ ] A rerun is served from the cache (0 new API calls).
- [ ] Correctness noticeably > null agent (sanity, not perfection).

---

## Phase 3 — Full roster in B0 + difficulty calibration

**Goal:** the real multi-agent system without Meko, and a scenario that is genuinely hard the first time.

**Give Claude Code:** `PRD.md` §5.2 (FR-10, 11), §5.3 (FR-14) · `ARD.md` §5, §7.1–7.2.

**Tasks**
1. N frontline agents (round-robin), specialist agent (≤8 steps, `FixProposal` output), situation agent (document → facts + change events).
2. Escalation routing with full history (B0 rule).
3. Run full scenario 1 (40 tickets, N=4) in B0.
4. **Calibration review (important):**
   - Are first-time situations escalated and expensive (many steps)?
   - Is a repeat situation in B0 *still* expensive? (It should be, since there's no memory.)
   - If frontline agents solve everything instantly, make the situations require cross-document reasoning.

**Exit gate**
- [ ] A full B0 run completes; tokens per ticket and escalation counts make sense.
- [ ] A short calibration note in `PROGRESS.md`: average steps for first-time vs repeat tickets in B0.

---

## Phase 4 — Shared memory (M): facts, applicability check, approval, expiry

**Goal:** the core idea working. A fix discovered once, approved, reused **correctly** by others, and expired on change.

**Give Claude Code:** `ARD.md` §4 (MemoryBackend), §5 (step protocol incl. `reuse_check`), §6 (M column), §7.3a, §7.3, §9, ADR-05/06/07/09/15 · `PRD.md` §5.3 (FR-16), §5.4, §5.5, §5.9 · `docs/meko-api-notes.md`.

**Tasks**
1. `MemoryBackend` interface + `FakeBackend` + **contract test suite**.
2. `MekoBackend` (MCP), built on the verified behaviour in `meko-api-notes.md`.
3. Registry (situation key → memory IDs, status, version).
4. **M** strategy:
   - situation facts via `memory_add`;
   - context via `context_search`, filtered by the registry;
   - fix proposals → approval queue → simulated supervisor (approve/reject only, latency L) → add + promote;
   - expiry on change events.
5. **Applicability check:**
   - the specialist writes fixes with explicit preconditions;
   - the runtime enforces a `reuse_check` step before any `final` that cites a fix;
   - `ReuseDecision` is logged.
6. Develop on `FakeBackend`. Then **one integration run on real Meko** (10 tickets, N=4, including a near-miss ticket).

**Exit gate**
- [ ] Contract tests pass on Fake (and on Meko with credentials).
- [ ] In the real-Meko run: a fix is proposed → approved → promoted → reused by a *different* frontline agent (log + portal), and one fix expires after a change event.
- [ ] Unapproved and outdated items never appear in any agent's context (test).
- [ ] The near-miss ticket is `distinguish`ed (or, if wrongly applied, the scorer flags it as false reuse).

---

## Phase 5 — B1, M-auto, metrics & pilot

**Goal:** all setups implemented, the report generated, and the **hypothesis checked on a small pilot**.

**Give Claude Code:** `PRD.md` §5.3 (FR-15, 17, 18), §5.6, §7 · `ARD.md` §6 (B1 column), §9, ADR-04/08.

**Tasks**
1. **B1:** one datapack per agent; isolation test (agent A can't retrieve agent B's memory).
2. **M-auto:** a flag on M (no approval).
3. Run lifecycle: create datapacks → upload KB → wait for indexing → run → teardown (delete datapacks).
4. Aggregation, charts, `REPORT.md` (+ `artifact_put`), including:
   - **paired per-seed deltas with bootstrap 95% CIs** and effect sizes (`scoring/stats.py`, tested on synthetic data with a known difference);
   - **token tables with all-input and uncached-input columns**;
   - **Meko call counts** (incl. `conversation_add_message` as the Meko-side extraction proxy);
   - **latency split** (LLM / Meko / tools);
   - **false/missed-reuse** and distinguish accuracy.
5. **Pilot:** 2 seeds × {B0, B1, M, M-auto} × N=4 on Gemini Flash-Lite, Groq, or a local 8B model on the RTX 5050 laptop, with the cache off.

**Exit gate (hypothesis gate)**
- [ ] The report renders with every PRD metric.
- [ ] Pilot shows: M tokens/ticket < B1 < B0 on repeat tickets, with M quality ≥ B1. Staleness is lower in M. **False-reuse rate is low enough** that M's correctness isn't hurt (if it is, improve preconditions/check prompts before scaling up).
- [ ] **If not:** stop. Diagnose (scenario too easy? retrieval too weak? prompt leakage?) and fix the design before Phase 6. Write the finding in `PROGRESS.md`.
- [ ] Meko quota used so far noted; credits status known.

---

## Phase 5b — Concurrency mode with in-flight dedup (gated stretch)

**Start only if:** the Phase 5 gate passed **and** today ≤ Dec 29. Otherwise skip to Phase 6 and note "not built" in `PROGRESS.md`.

**Goal:** show that shared memory also prevents *simultaneous* duplicate work, not just later rediscovery.

**Give Claude Code:** `PRD.md` §5.11 · `ARD.md` §7.3b, ADR-16/17, testing row "Concurrency".

**Tasks**
1. `sim/scheduler.py`: a discrete-event loop in simulated time with fixed tie-breaking. Agent busy time = steps × step cost + tool calls × tool cost (configurable).
2. `governance/claims.py`: create/check/release/expire claims (M only), stored via `memory_add` + registry.
3. Frontline `wait_for_claim` action; parked tickets resume when the fix is approved.
4. Metrics: duplicate in-flight investigations, specialist workload, simulated passenger wait time (p50/p95).
5. CLI flag `--mode concurrent`.

**Exit gate**
- [ ] Same seed ⇒ identical event order (test).
- [ ] In a logged M run, at least one duplicate investigation is prevented by a claim; in B1 the same situation is investigated more than once concurrently.
- [ ] No deadlocks: claims expire on timeout (test).

---

## Phase 6 — Kaggle benchmark (full + scaling + concurrency group)

**Goal:** final numbers, reproducible.

**Give Claude Code:** `PRD.md` §6, §7, §9 · `ARD.md` §10 (benchmark view).

**Tasks**
1. Kaggle notebook: start vLLM (OpenAI-compatible) with the chosen open model; install the repo; read secrets; run the matrix; export results.
2. **Model choice:** test 2–3 candidates (8B and ~14B class, 4-bit) on 20 tickets for JSON validity, step-following and applicability-check accuracy. Prefer ~14B if it fits the 2× T4 setup. Record the choice. Enable and log vLLM prefix-cache stats.
3. Resumable run matrix (setup × seed × N), sequential (10-datapack cap), with logging of quota use.
4. Main runs: 10 seeds × {B0, B1, M, M-auto} × N=4.
5. Scaling runs: {B1, M} × N ∈ {2, 8} (seeds per the budget plan).
5b. *(If Phase 5b was built)* Concurrency group: {B1, M} × N=4 × `--mode concurrent` (10 seeds, or 5 if quota is short; state it).
6. Final `REPORT.md` + `METHODOLOGY.md` (all caveats from PRD NFR-7).

**Exit gate**
- [ ] Every planned run completed or explicitly descoped (documented).
- [ ] The results table and scaling chart are final; numbers are reproducible from the logs.
- [ ] One **demo run** recorded with full conversation logging (for replay + portal traces).

---

## Phase 7 — Dashboard

**Goal:** a professional replay of the story, plus results.

**Give Claude Code:** `PRD.md` §5.8 · `ARD.md` §2, §10 (demo view), ADR-12 · one recorded run folder.

**Tasks**
1. FastAPI: list runs, SSE replay stream from logs, results endpoint.
2. React UI:
   - **Storm Ops** (feed, agent lanes, shared memory panel, approval queue, timeline, token line);
   - **Comparison** (B1 vs M on the same situation);
   - **Results** (table, scaling chart, first-vs-repeat, quality/staleness).
3. (P1) interactive approve/reject + a trace panel linking to the Meko portal.
4. Design pass: dark ops-center look, readable at 1080p.

**Exit gate**
- [ ] The full replay of the demo run plays smoothly at 2–4× speed.
- [ ] Every demo moment in `CONCEPT.md` §8 is visible on screen.

---

## Phase 8 — Docs, demo, submission

**Tasks**
1. README: problem, architecture diagram, how Meko is used (feature table), setup, reproduce, results, limitations.
2. Record the video (under 5 minutes) following `CONCEPT.md` §9. Show a real Meko portal trace.
3. Fresh-clone test: follow the README on a clean environment.
4. Submit on HackerEarth: video link, repo link, docs.

**Exit gate**
- [ ] Submitted by **Jan 16**.

---

## 4. Quota budget by phase (free tiers)

| Phase | Gemini Flash-Lite (≈500 req/day) | Meko searches (1,000 free per type) |
|---|---|---|
| 0 | <10 | <50 |
| 1 | 0 | 0 |
| 2–3 | ~100–300/day with cache (mostly cache hits after the first run) | 0 (Fake) |
| 4 | ~200 | ~100 (one integration run) |
| 5 | ~1,500 over 3–4 days (pilot) | ~600 (pilot) |
| 6 | 0 (Kaggle model) | **~6,000+ → needs credits** (PRD §9) |
| 7–8 | 0 (replay) | <50 |

**Rule:** if Meko credits haven't arrived by Dec 25, switch Phase 6 to the reduced plan in PRD §9.

**Local option:** when the borrowed RTX 5050 laptop (8 GB VRAM, 32 GB RAM) is available, run phases 2–5 against a local 7–9B model via Ollama (OpenAI-compatible endpoint). That removes the Gemini daily limit from development. The final benchmark still uses **one** model for all numbers (Kaggle ~14B preferred).

## 5. What NOT to build (anti-scope-creep list)
- No LLM router, no agent framework (LangGraph/CrewAI/AutoGen): the orchestrator and step loop are plain Python (ADR-01, ADR-14).
- No real threads/async concurrency in benchmark runs: concurrency is simulated in event time (ADR-16).
- No native function-calling, no streaming LLM output.
- No auth, no database server for the app: JSONL logs + SQLite for local registry/state.
- No live mode before the replay dashboard works.
- No extra setups beyond B0, B1, M, M-auto unless everything else is done.
- No prompt tuning per setup: one prompt version for all setups.

## 6. Risk checkpoints

| Date | Check | If it fails |
|---|---|---|
| Dec 10 | Phase 0 answers | Apply the PRD §11 fallbacks; update ARD ADRs |
| Dec 20 | B0 calibration: first-time tickets are expensive | Redesign situations (cross-document) before building M |
| Dec 25 | Meko credits granted? | Switch to the reduced benchmark plan |
| Dec 28 | Pilot hypothesis gate (incl. false-reuse check) | Diagnose before the Kaggle runs; **skip Phase 5b** |
| Dec 29 | Go/no-go for Phase 5b | If behind schedule, skip concurrency mode; it's a stretch |
| Jan 4 | Benchmark complete | Descope scaling to N ∈ {2, 4} |
| Jan 10 | Dashboard replay works | Fall back to terminal + portal + charts for the video |
