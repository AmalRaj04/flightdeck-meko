# Flightdeck — Progress

> Living checklist. Update **during** work, not after. Tick items as they finish; log deviations immediately.
> Plan source: `IMPLEMENTATION_PLAN.md`. Acceptance criteria: `PRD.md` §8. Rules and workflow: `../CLAUDE.md`.

## Status snapshot

| | |
|---|---|
| **Current phase** | Phase 0 — **exit gates met** (real Gemini + Meko runs 2026-12-16). Manual portal checks done 2026-12-17 (datapack cap of 50 is lifetime). Open: Discord questions. Phase 1 waits for the user's go-ahead |
| **Last updated** | 2026-12-16 |
| **Submit by** | Jan 16, 2027 (hard deadline Jan 17, 11:59 PM PT) |
| **Phase dates** | Not followed — the per-phase dates in `IMPLEMENTATION_PLAN.md` are dropped; phase order and exit gates still apply |
| **Meko tier** | Standard (paid) — free-tier quotas no longer apply; real limits recorded by the Phase 0 spike |
| **Dev LLM** | `gemini-3.5-flash-lite` (OpenAI-compatible endpoint; free tier ≈15 RPM / 500 RPD per third-party reports — confirm in AI Studio) |

Legend: `[ ]` todo · `[x]` done · `[~]` in progress · `[-]` descoped (say why)

---

## Pre-flight

- [x] Read CONCEPT, PRD, ARD, SPEC, IMPLEMENTATION_PLAN
- [x] `CLAUDE.md` and `docs/PROGRESS.md` created
- [x] Schedule: phase dates dropped (user decision)
- [x] Dev LLM: Gemini Flash-Lite
- [ ] RTX 5050 laptop available for local models? (optional)
- [x] Meko API key + MCP URL in `.env`; owner role confirmed (`memory_promote` succeeded)
- [x] Gemini API key in `.env`; model `gemini-3.5-flash-lite`
- [ ] Verify "Nimbus Air" is not a real airline (CONCEPT §4)

---

## Phase 0 — Setup & Meko spike
SPEC §1, §2, §7.1, §12 · ARD §4, §9, §11, §14 · PRD §3, §12

**Tasks**
- [x] Repo skeleton per ARD §13 (`uv` project, `.env.example`, `.gitignore` incl. `.DS_Store`/`.env`, pre-commit ruff + mypy, pytest)
- [x] `llm/client.py` minimal: OpenAI-compatible JSON call, usage capture (cached/uncached split), 1 retry, JSONL logging
- [x] `flightdeck llm-smoke` command (`scripts/llm_smoke.py`) — real call OK: 113 prompt / 13 completion tokens, 3.8 s
- [x] `flightdeck meko-spike` (`scripts/meko_spike.py`) — run against real Meko 2026-12-16; spike datapack deleted. Results in `docs/meko-api-notes.md`:
  - [x] `tools/list` — 49 tools, all documented ones present
  - [x] `datapack_create` / `datapack_delete` from code (needs a bootstrap `conversation_id`)
  - [x] `memory_add` with `metadata` (JSON string) — returned by both searches; searchable in ≈2 s
  - [x] `run_id` — trace-only on add; `memory_search(run_id=<conversation_id>)` filters; `agent_id` never filters
  - [x] `memory_promote` from code — no confirmation. Promoted memory found only by `knowledgebase_search`
  - [x] `memory_update` / `memory_delete_by_id` on a promoted memory — refused (`memory_is_promoted`); private OK
  - [x] KB upload → `completed` in ≈9 s → found by `knowledgebase_search`
  - [x] Portal trace checked 2026-12-17: conversation + decision trace visible. `track_token_usage` numbers and extraction **tokens** not shown (only "3 llm calls", "5 memories extracted"); disclosed as a limitation
  - [x] Latency p50: `context_search` 2.1 s, `memory_search` 1.6 s, `memory_add` 1.4 s
  - [x] Standard-tier limits — read from the portal Usage page 2026-12-17 (quota tracker). ❌ Deleted datapacks still count toward the cap of 50
- [ ] Post remaining Discord questions (PRD §12) — user posts; credits no longer needed (Standard tier)

**Exit gate**
- [x] One LLM call logged with real token counts (`results/spike/calls.jsonl`)
- [x] `meko-api-notes.md` answers all 6 open questions in ARD §14
- [x] Decision noted for ADR-04 / 05 / 06 / 13 (ADR-06 fallback applied; ADR-05 retrieval caveat)

**Next steps (user)**
1. Post the 5 Discord questions in `meko-api-notes.md` (the datapack cap is the important one).
2. Say whether to commit Phase 0 and tag `phase-0`.
3. Say "go" for Phase 1 (planning first).

**Notes**
- Built: `flightdeck/config.py` (Settings from `.env`, typed `RunConfig` + `config_hash`), `telemetry.py` (JSONL, SPEC §11.2 shapes), `llm/client.py`, `memory/mcp_session.py` (logged MCP wrapper, reusable by `MekoBackend` in Phase 4), `memory/meko_spike.py`, Typer CLI. 18 offline tests pass; ruff + `mypy --strict` clean.
- Installed Python MCP SDK is **v2.3** (`mcp.Client`, `httpx2`), newer than the docs assumed; auth header is configurable (`MEKO_AUTH_HEADER` / `MEKO_AUTH_SCHEME`, default Bearer) because Meko's exact header is unverified.
- Spike fits arguments to each tool's live `inputSchema` and reports mismatches, so a schema that differs from the docs shows up as a finding instead of a crash. Connection failures report the plain HTTP status (401 → key/header, 404 → URL).
- If Meko asks for confirmation on `memory_promote` via MCP elicitation, the spike accepts it by default and records it (`--decline-elicitation` to refuse) — that itself answers ADR-05.
- Ruff 0.17 reformats Python blocks inside markdown; `*.md` is now excluded so the design docs are never touched.
- Real-Meko run 1 failed on schemas (`conversation_id` required everywhere; `metadata` must be a string; KB upload needs `content_hash` + `content_head_base64`). Spike rewritten to the live schemas; datapack bootstrapped from a conversation in the default datapack. Guard added: if the spike datapack isn't created, the spike stops (never writes into real datapacks).
- `MekoSession.call` now also raises on soft errors (`{"error": ...}` in a normal result). KB upload uses `httpx2` (urllib had no CA bundle on python.org Python).
- Meko payloads carry the account holder's name/email/user id → `telemetry.scrub` redacts them in every log and in the notes. 19 offline tests pass.
- **Design impact for Phase 4:** promoted fixes are invisible to `context_search` (KB distance ≈1.0 vs cutoff) → M/M-auto retrieval must add `knowledgebase_search` (hits with `source="memory"`). Promoted memories are immutable and lose `metadata` → registry keyed by `memory_id` is the expiry mechanism. ARD ADR-04/05/06 and SPEC §7.1 updated.
- Gemini returned no `cached_tokens` for a 113-token prompt (implicit caching needs long prompts) — re-check cached/uncached split in Phase 2 with real-sized prompts. `bench/configs/default.yaml` pricing (0.10/0.40) predates `gemini-3.5-flash-lite` (≈0.30/2.50 per 1M) — update before reporting estimated cost.

---

## Phase 1 — Scenario, ground truth, scorer (no LLM)
SPEC §3, §10.1–10.2, §11.1, §15 · PRD §5.1, §5.7 · ARD §3 (C1–C3, C12), §8, §12

**Tasks**
- [ ] Pydantic data model (ARD §8 / SPEC §3)
- [ ] Situation catalog (≥14 templates), 8–12 sampled per seed, each with preconditions + resolution timeline
- [ ] 2–3 near-miss pairs (e.g. partner vs non-partner connecting carrier)
- [ ] 2–3 change events
- [ ] Docs from Jinja templates with seeded variation: 3–4 policies, 6–10 bulletins, 2–4 partner notices; each situation needs ≥2 evidence docs
- [ ] ~40 tickets (min 30), ≥60% repeats, paraphrased text (3–6 variants/situation), near-miss pairs ≥2 each
- [ ] Ground-truth engine (`truth_for`) + compensation rules engine
- [ ] World simulator: clock, doc injection, seat/hotel availability
- [ ] Scorer: correctness, consistency, staleness, rediscovery, false/missed reuse, distinguish accuracy
- [ ] Oracle agent + null agent (scorer tests only)
- [ ] CLI: `flightdeck data --seed N`, `flightdeck score --run <dir>`, `flightdeck oracle`
- [ ] Tests: `test_determinism`, `test_resolvable`, `test_oracle_null`, `test_reuse_metrics`

**Exit gate**
- [ ] Same seed ⇒ identical hash (test)
- [ ] Oracle = 1.0; null ≈ 0; consistency/staleness unit tests pass
- [ ] Near-miss apply ⇒ false reuse; skipped applicable fix ⇒ missed reuse (tests)
- [ ] **User reads 3 bulletins + 10 tickets**: realistic, and answers findable only by reading documents

**Notes:**

---

## Phase 2 — Vertical slice: one frontline agent, B0
SPEC §4, §5, §9.1, §9.3, §11 · ARD §4–6, ADR-01/02/03/10 · PRD FR-8, 9, 12, 13

**Tasks**
- [ ] LLM client: JSON step protocol, Pydantic validation, 1 retry, response cache (on in dev), per-call logging with cached/uncached prompt tokens
- [ ] Tools: `booking_lookup`, `flight_availability`, `compensation_rules`, `doc_search` (B0 = docs in prompt)
- [ ] Agent runtime (bounded step loop) + frontline agent + `prompts/frontline.v1.md`
- [ ] `ContextStrategy` interface + B0 implementation
- [ ] Orchestrator (single agent) + responder template + telemetry JSONL (`calls.jsonl`, `decisions.jsonl`, `events.jsonl`, `meta.json`)
- [ ] `flightdeck run --setup B0 --seed 1 --agents 1 --tickets 10`
- [ ] Tests: step-budget enforcement, JSON retry, cache hit/miss logging

**Exit gate**
- [ ] 10 tickets run; `calls.jsonl` has tokens for every call; resolutions scored
- [ ] Rerun served from cache (0 new API calls)
- [ ] Correctness noticeably > null agent

**Notes:**

---

## Phase 3 — Full roster in B0 + difficulty calibration
SPEC §5.3, §6.1 (B0), §9.1 · PRD FR-10, 11, 14 · ARD §5, §7.1–7.2

**Tasks**
- [ ] N frontline agents (round-robin `ticket_idx % N`), specialist (≤8 steps, `FixProposal`), situation agent (doc → facts + changes)
- [ ] B0 escalation with full history
- [ ] Full scenario 1 (40 tickets, N=4) in B0
- [ ] **Calibration review:** first-time situations escalated and expensive? repeats in B0 still expensive? If everything is solved instantly → make situations need cross-document reasoning

**Exit gate**
- [ ] Full B0 run completes; tokens/ticket and escalation counts make sense
- [ ] Calibration note below: avg steps first-time vs repeat in B0

**Calibration note:** _(fill in)_

---

## Phase 4 — Shared memory (M)
SPEC §6, §7, §8.1–8.2 · PRD FR-16, §5.4, §5.5, §5.9 · ARD §4–9, ADR-05/06/07/09/15 · `meko-api-notes.md`

**Tasks**
- [ ] `MemoryBackend` interface + `FakeBackend` (BM25) + contract test suite
- [ ] `MekoBackend` (MCP) based on verified behaviour
- [ ] Registry (SQLite): fact / fix / claim, status, version
- [ ] M strategy: facts via `memory_add`; `context_search` filtered by registry; proposals → approval queue → simulated supervisor (approve/reject only, latency L=2) → add + promote
- [ ] Expiry on change events (`[OUTDATED since HH:MM]` or `[REPLACES id]` fallback)
- [ ] Applicability check: specialist writes fixes with preconditions; runtime enforces `reuse_check` before any `final` citing a fix; `ReuseDecision` logged
- [ ] Context block rendering (SPEC §6.2) with token-budget truncation order
- [ ] Tests: `test_isolation` (M), `test_step_rules`, contract tests
- [ ] **One real-Meko integration run** (10 tickets, N=4, includes a near-miss ticket)

**Exit gate**
- [ ] Contract tests pass on Fake (and Meko with credentials)
- [ ] Real run: fix proposed → approved → promoted → reused by a *different* frontline agent (log + portal); one fix expires after a change
- [ ] Unapproved/outdated items never appear in any agent context (test)
- [ ] Near-miss ticket `distinguish`ed (or flagged as false reuse)

**Notes:**

---

## Phase 5 — B1, M-auto, metrics, stats & pilot
SPEC §6.1 (B1, M-auto), §10, §11.4 · PRD FR-15, 17, 18, §5.6, §7 · ARD §6, §9, ADR-04/08/18/19

**Tasks**
- [ ] B1: one datapack per agent + isolation test (A can't retrieve B's memory)
- [ ] M-auto flag
- [ ] Run lifecycle: create datapacks → upload KB → wait for indexing → run → teardown
- [ ] `scoring/stats.py`: paired per-seed deltas, bootstrap CI (10k), Cohen's d_z; tested on synthetic data
- [ ] Aggregation + charts + `REPORT.md` (+ `artifact_put`): all-input vs uncached tokens, Meko call counts (incl. `conversation_add_message` proxy), latency split, false/missed reuse, distinguish accuracy
- [ ] Quota guard (per-run search/add counters, clean resumable abort)
- [ ] **Pilot:** 2 seeds × {B0, B1, M, M-auto} × N=4, cache off

**Exit gate (hypothesis gate)**
- [ ] Report renders every PRD metric
- [ ] Pilot: M tokens/ticket < B1 < B0 on repeat tickets, M quality ≥ B1, staleness lower in M, false-reuse rate low enough
- [ ] If not: STOP, diagnose (scenario too easy? retrieval weak? prompt leakage?), write finding below
- [ ] Meko quota used so far noted; credits status known

**Pilot findings:**

---

## Phase 5b — Concurrency mode + claims *(GATED stretch)*
Start only if the Phase 5 pilot gate passed. Otherwise mark `[-]` and move to Phase 6.

- [ ] Go/no-go decided (date + reason): _____
- [ ] `sim/scheduler.py` discrete-event loop (ties `(time, event_type_rank, id)`; rank doc=0, approval=1, agent_free=2, ticket=3)
- [ ] `governance/claims.py` (M only): create/check/release/expire
- [ ] Frontline `wait_for_claim`; parked tickets resume on approval
- [ ] Metrics: duplicate in-flight investigations, specialist workload, simulated wait p50/p95
- [ ] CLI `--mode concurrent`
- [ ] Tests: deterministic event order; claim prevents duplicate; timeout expiry

**Exit gate**
- [ ] Same seed ⇒ identical event order
- [ ] ≥1 duplicate investigation prevented by a claim in M; B1 duplicates concurrently
- [ ] No deadlocks (claims expire)

---

## Phase 6 — Kaggle benchmark
SPEC §14 · PRD §6, §7, §9 · ARD §10

**Tasks**
- [ ] Model choice: test 2–3 candidates (8B / ~14B, 4-bit) on 20 tickets — JSON validity, step-following, applicability accuracy; record choice; log vLLM prefix-cache stats
- [ ] Kaggle notebook: vLLM (`--enable-prefix-caching`), repo at pinned commit, secrets, batches by setup with `--resume`
- [ ] Main: 10 seeds × {B0, B1, M, M-auto} × N=4
- [ ] Scaling: {B1, M} × N ∈ {2, 8} (seeds per budget plan; state if 5)
- [ ] *(if 5b built)* Concurrency group: {B1, M} × N=4 × concurrent
- [ ] `flightdeck cleanup --prefix fd-` after runs
- [ ] Final `REPORT.md` + `docs/METHODOLOGY.md` (all NFR-7 caveats)
- [ ] One **demo run** with full conversation logging (for replay + portal traces)

**Exit gate**
- [ ] Every planned run completed or explicitly descoped (documented)
- [ ] Results table + scaling chart final and reproducible from logs
- [ ] Demo run recorded

**Run matrix tracker** (fill as runs complete)

| Setup | N | Seeds done | Notes |
|---|---|---|---|
| B0 | 4 | 0/10 | |
| B1 | 4 | 0/10 | |
| M | 4 | 0/10 | |
| M-auto | 4 | 0/10 | |
| B1 | 2 | 0/10 | |
| M | 2 | 0/10 | |
| B1 | 8 | 0/10 | |
| M | 8 | 0/10 | |

---

## Phase 7 — Dashboard
SPEC §11.3, §13 · PRD §5.8 · ARD §2, §10, ADR-12

- [ ] FastAPI: `/api/runs`, SSE `/stream?speed=`, `/api/compare`, `/api/results`, `/api/decisions/...`
- [ ] React UI: Storm Ops (feed, agent lanes, memory panel, approval queue, timeline, token line)
- [ ] Compare view (B1 vs M, same situation)
- [ ] Results screen (table with CIs, scaling chart, first-vs-repeat, reuse correctness, staleness)
- [ ] Decision drawer
- [ ] *(P1)* interactive approve/reject; trace panel + portal link
- [ ] Dark ops-center design pass, readable at 1080p

**Exit gate**
- [ ] Full demo-run replay smooth at 2–4×
- [ ] Every CONCEPT §8 demo moment visible on screen

---

## Phase 8 — Docs, demo, submission

- [ ] README: problem, architecture diagram, Meko usage table, setup, reproduce, results, limitations
- [ ] Demo video < 5 min (CONCEPT §9), includes a real Meko portal trace
- [ ] Fresh-clone test following the README
- [ ] Repo public
- [ ] Submit on HackerEarth (video, repo, docs) — **by Jan 16**

---

## Acceptance criteria (PRD §8) — final check

- [ ] `docs/meko-api-notes.md` confirms tool schemas, promotion from code, expiry on promoted memories, B1 isolation method
- [ ] `flightdeck data --seed 1` deterministic + ground truth; tests pass
- [ ] One scenario end to end in B0, B1, M, M-auto, with logs and scores
- [ ] M shows facts, an approved+promoted fix reused by another agent, and an expired fix — visible in the Meko portal with token usage
- [ ] Near-miss ticket correctly `distinguish`ed in a test run; false/missed-reuse metrics in the report
- [ ] Pilot (2 seeds × 4 setups) produces `REPORT.md` with CIs, cached/uncached tokens, latency split
- [ ] *(if built)* Concurrency mode: claim prevents ≥1 duplicate in a logged run
- [ ] Full benchmark completes; report includes the scaling chart
- [ ] Dashboard replays a recorded run with B1-vs-M comparison
- [ ] README lets a stranger reproduce results
- [ ] Video < 5 min; repo public; submitted by Jan 16

---

## Risk checkpoints

Gates without dates — checked when the relevant phase ends.

| After | Check | If it fails | Result |
|---|---|---|---|
| Phase 0 | Meko assumptions verified | Apply PRD §11 fallbacks, update ADRs | |
| Phase 3 | B0 calibration: first-time tickets expensive | Redesign situations (cross-document) before building M | |
| Phase 5 | Pilot hypothesis gate (incl. false-reuse) | Diagnose before Kaggle; skip 5b | |
| Phase 6 | Benchmark complete | Descope scaling to N ∈ {2, 4} | |
| Phase 7 | Dashboard replay works | Terminal + portal + charts for the video | |

## Quota tracker

| Resource | Limit | Used | Notes |
|---|---|---|---|
| Gemini `gemini-3.5-flash-lite` requests | ~500/day, ~15/min (free; confirm in AI Studio) | 1 | |
| Meko memory searches | 5,000 / month (resets 1 Jan UTC) | portal 0 (spike made ~150) | Full benchmark needs ~7,000 searches in total across both types; Dec + Jan budgets both usable before submission |
| Meko KB searches | 5,000 / month (resets 1 Jan UTC) | portal 0 | M/M-auto add one KB search per retrieval for promoted fixes |
| Meko memory adds | 30,000 / month | portal 0 | |
| Meko conversation turns | 10,000 / month | 0 | Minimal logging in benchmark runs (ADR-09) |
| Meko Workbench tokens | 50M / month | 0 | Not used by us |
| Meko KB file storage | 5.0 GB, does not reset | 0 B | |
| Meko datapacks | 50 **ever created** (deletes don't free a slot — confirmed 2026-12-17) | 4 | **46 left for the whole project.** Don't rerun `meko-spike` casually: each run uses one |

**Datapack budget (deleted datapacks count — confirmed):** B1 needs about N+2 datapacks per run, so B1 alone at N=4 × 10 seeds ≈ 60, and the full plan with scaling ≈ 240. That exceeds 50. Fallbacks for Phase 4 if confirmed: reuse a fixed pool of B1 datapacks and wipe them with `memory_delete_all` between runs (B1 never promotes, so wiping works); give M/M-auto a fresh datapack per run (≈20–40 total), since promoted memories can't be deleted. Decide in the Phase 4 plan.

Portal read 2026-12-17 (Usage page, Standard tier). Portal counters showed 0 searches/adds while the spike had made ~150 calls — counters may lag or not count MCP calls; re-check later before trusting our own log vs. the portal.

## Decisions & deviations log

| Date | Decision / deviation | Docs updated |
|---|---|---|
| 2026-12-15 | Progress file kept at `docs/PROGRESS.md` (the path IMPLEMENTATION_PLAN §3 names); `CLAUDE.md` at repo root | — |
| 2026-12-15 | **Phase dates dropped** (user decision). Phase order, exit gates and the Jan 16 submission stay. Date-based gates (e.g. Phase 5b "today ≤ Dec 29", "credits by Dec 25") replaced by phase-outcome gates | PROGRESS, CLAUDE.md |
| 2026-12-15 | **Meko Standard (paid) tier.** Free-tier limits, the credit request and the PRD §9 reduced-volume fallback are no longer driving constraints; actual limits recorded by the spike | PROGRESS, CLAUDE.md |
| 2026-12-15 | Dev LLM = Gemini Flash-Lite; env managed with `uv` | — |
| 2026-12-15 | Spike logic lives in `flightdeck/memory/meko_spike.py` (so the `flightdeck meko-spike` CLI can import it); `scripts/meko_spike.py` is a thin wrapper. Extra CLI command `llm-smoke` (not in SPEC §12) for the Phase 0 LLM gate | — |
| 2026-12-15 | Response cache deferred to Phase 2 (as IMPLEMENTATION_PLAN puts it there) | — |
| 2026-12-16 | Dev LLM model id = `gemini-3.5-flash-lite` (current stable Flash-Lite; JSON mode, OpenAI-compatible) | PROGRESS |
| 2026-12-16 | ADR-04 kept (datapack per agent). ADR-05 kept, but M/M-auto `search()` adds `knowledgebase_search` for promoted fixes. ADR-06 → registry fallback (promoted memories immutable). ADR-13 confirmed (`Authorization: Bearer`) | ARD ADR-04/05/06, SPEC §7.1, meko-api-notes |
| 2026-12-16 | Personal data from Meko responses is redacted before logging (`telemetry.scrub`) | — |
| 2026-12-17 | Datapack cap is lifetime (deleted ones count; 46 left). B1 datapack-per-agent-per-run (ADR-04) can't scale; Phase 4 plan must use a reusable B1 pool wiped with `memory_delete_all`, fresh datapacks only for M/M-auto | PROGRESS, meko-api-notes (ARD ADR-04 to update in the Phase 4 plan) |
| 2026-12-17 | No `conversation_add_message` in benchmark runs: one message caused 5 Meko-extracted memories that would leak into search hits. Demo run only (stricter than ADR-09) | meko-api-notes (ARD ADR-09 to update in Phase 4) |

## Doc inconsistencies spotted (resolve before/while building)

- **Ticket count:** CONCEPT §7 says ~60 tickets/scenario; PRD FR-5 and SPEC §2.2 say ~40 (min 30). Working assumption: **40** (PRD/SPEC), reduce to 30 under quota pressure.
- **Ordering:** PRD §5.9–5.11 appear before §5.8; cosmetic only.
- **Meko promotion visibility:** M-auto "shared immediately" still runs expiry (SPEC §6.1) — confirm intended (only the approval filter differs).

## Open questions for Discord

Phase 0 questions 1–3 and 6 are answered by the spike (see `meko-api-notes.md`). Still open:

1. Datapack cap (50, "doesn't reset"): do deleted datapacks still count toward it? Our benchmark creates one per B1 agent per run. Also: do MCP searches show on the Usage page (it showed 0 after ~150 calls)?
2. Does `track_token_usage` / the portal show Meko-side extraction tokens?
3. Promoted memories never returned by `context_search` (KB distance ≈1.0) — intended? `MEMORY_SEARCH_INCLUDE_PROMOTED` available?
4. ETA for mutable promoted memories (GH #314)?
