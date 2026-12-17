# CLAUDE.md — Flightdeck

Guidance for Claude Code working in this repo. Read this first every session, then `docs/PROGRESS.md`.

## What this project is

**Flightdeck** is a benchmark + demo for the ContextCon hackathon (HackerEarth × Yugabyte; primary theme "Token Efficiency", secondary "Agentic Support"). It measures what **sharing** a Meko memory between AI support agents saves during a flight-disruption crisis (fictional carrier *Nimbus Air*, synthetic data only).

> Shared memory turns N rediscoveries into one.

Setups compared on identical tickets, model and prompts (only context handling differs):

| Setup | Meaning |
|---|---|
| **B0** | No Meko. Full bulletins/policies in prompt; full histories on escalation |
| **B1** | Meko, **private** memory — one datapack per agent, nothing shared |
| **M** | Meko, **shared** memory — shared situation facts, human-approved fixes (`memory_promote`), expiry |
| **M-auto** | Like M but fixes shared without approval |

Roles: N frontline agents (2/4/8), one situation agent, one specialist, a simulated (benchmark) or interactive (demo) human supervisor.

**Deadline:** submit by **Jan 16, 2027** (hard deadline Jan 17, 11:59 PM PT). Solo builder. Meko is on the **Standard (paid) tier**; everything else stays free (Gemini free tier, Kaggle GPU, local Ollama).

**Phase dates in `IMPLEMENTATION_PLAN.md` are not followed** (user decision). Keep the phase order and exit gates; ignore per-phase target dates and any date-based gate.

## Status

Current phase and checklist: `docs/PROGRESS.md`. Do not start a phase until the user says so.

## Source-of-truth docs (`docs/`)

| Doc | Answers | Use it for |
|---|---|---|
| `CONCEPT.md` | why | Pitch, experiment design, demo story |
| `PRD.md` | what | Requirements (FR-/NFR-/G- IDs), acceptance criteria §8, benchmark protocol §7 |
| `ARD.md` | structure | Components, interfaces, ADR-01…19, testing strategy, repo layout |
| `SPEC.md` | exact details | Schemas, formulas, file formats, CLI, config — **implement against this** |
| `IMPLEMENTATION_PLAN.md` | order | Phases, tasks, exit gates, which doc sections each phase needs |
| `PROGRESS.md` | where we are | Living checklist — **keep it updated** |

**Precedence:** ARD decisions win over SPEC; update SPEC when they disagree. SPEC v2 replaces v1 (never use v1 ideas: precedent/entitlement pipeline). Anything marked **[VERIFY]** depends on Phase 0 findings in `docs/meko-api-notes.md` — do not code against an unverified Meko behaviour.

## Non-negotiable rules

1. **Fairness.** Setups differ *only* in context handling. Same tickets, round-robin assignment, model, temperature 0, prompts, tools, k, budgets. **Never edit a prompt per setup.** Agents never import Meko or a setup — they call only `ctx.build_context(...)` and the tools.
2. **Hidden truth.** `situation_key_truth`, `resolution_timeline` and all ground truth are visible only to the scorer and simulated supervisor — never to agents, prompts or logs shown to agents.
3. **Determinism.** Same seed ⇒ identical scenario (hash-tested). Use the run's seeded `random.Random(seed)`, never global `random`. No LLM in scenario generation. Orchestrator is plain deterministic code (no LLM router, ADR-01).
4. **No agent frameworks** (LangGraph/CrewAI/AutoGen) and no native function-calling — own step loop with a Pydantic-validated JSON step protocol (ADR-03, ADR-14). Every token must be attributable.
5. **Measure at the source.** Every LLM call and every Meko call is logged to JSONL with tokens (cached/uncached split) and latency. Our logs are the token source of truth; the Meko portal is proof/visuals only (ADR-08).
6. **Scoring by code, never an LLM judge.** The simulated supervisor may only approve/reject — it never edits or supplies answers.
7. **Reuse must be correct.** Mandatory `reuse_check` (apply / distinguish) before any fix is applied; fixes carry explicit preconditions; false-reuse and missed-reuse are reported. Near-miss situations are required in every scenario.
8. **Honest stats.** Paired per-seed deltas, 10,000-resample bootstrap 95% CIs, effect sizes; report "no significant difference" when the CI crosses zero. Report all-input and uncached-input tokens side by side. Disclose Meko-side extraction tokens as a limitation.
9. **Fake first, real second.** Develop on `FakeBackend` + cached LLM responses; hit real Meko/LLM only at integration checkpoints to protect quotas. LLM cache must be **off** for benchmark runs.
10. **Secrets** only via env / Kaggle Secrets; `.env` is git-ignored. Never print or commit keys.
11. **Privacy of the user's identity** — keep personal details out of code, docs and any external service calls.

## Never cut / cut order

**Never cut:** B1, human approval, expiry, applicability check, objective scoring, bootstrap CIs.
**Cut order if behind:** P2 items → live dashboard mode → concurrency mode (Phase 5b) → M-auto in scaling → scaling at N=8.

Anti-scope-creep (IMPLEMENTATION_PLAN §5): no extra setups, no live mode before replay works, no real threads in benchmark runs, no auth/DB server (JSONL + SQLite only), no per-setup prompt tuning.

## Stack & conventions (SPEC §1)

- Python 3.11+, `uv`; Pydantic v2 for all records/agent I/O; `mypy --strict` on `flightdeck/`; ruff + ruff-format + pre-commit; pytest (`-m meko`, `-m llm` markers for credentialed tests).
- LLM via `openai` SDK against any OpenAI-compatible `base_url` (Gemini Flash-Lite / Groq / Ollama / vLLM).
- Meko via the Python MCP SDK (streamable HTTP) behind `MekoBackend`; `FakeBackend` (BM25) must pass the same contract tests.
- Typer CLI; FastAPI + SSE and React + Vite + TS + Tailwind + Recharts for the dashboard (Phase 7 only).
- Times = int **minutes since storm start** (+ `HH:MM` display). IDs are prefixed (`T-0001`, `D-007`, `S-VIE-PARTNER`, `F-0003`, `C-0002`).
- Every result file embeds a `RunMeta` header. `run_id = {setup}-n{N}-s{seed}-{mode}-{config_hash}`.
- Agent ids: `<setup>.<role><i>` (e.g. `M.fl2`, `B1.spec`).
- Repo layout: ARD §13 (package `flightdeck/`, plus `bench/`, `web/`, `results/`, `tests/`; the ARD's top-level `flightdeck/` folder = this repo root).

Planned CLI (SPEC §12): `flightdeck data | run | bench | score | report | oracle | meko-spike | cleanup`.

## Meko cheat-sheet (verify in Phase 0 before relying on it)

- Tier: **Standard** (the free-tier numbers in PRD §3 — 1,000 searches/type, 10 datapacks — no longer bind). Actual limits go in `docs/meko-api-notes.md` and the PROGRESS quota tracker. The full benchmark needs ~7,000 searches; keep the per-run quota guard anyway.
- `memory_search` returns all of the user's memories regardless of `agent_id` ⇒ **B1 isolation = separate datapack per agent** (ADR-04), so runs are sequential and datapacks are deleted at teardown.
- `memory_promote` is one-way and may need interactive confirmation [VERIFY]; expiry therefore uses a **local SQLite registry** + `memory_update`/`[REPLACES id]` fallback (ADR-06).
- KB indexing is async — situation facts go through `memory_add` (immediately searchable), documents through the KB (ADR-07).
- `conversation_add_message` triggers Meko-side LLM extraction we cannot count → minimal conversation logging in benchmark runs (ADR-09).

## How to work (per phase)

1. Read this file and `docs/PROGRESS.md`. Confirm which phase we are in.
2. Load **only** the doc sections that phase lists in `IMPLEMENTATION_PLAN.md` §3 (plus matching SPEC sections).
3. **Plan first, then wait for the user's OK** before writing code.
4. Build to the phase's tasks; write the tests the phase calls for (SPEC §15).
5. Run the exit-gate checks and report results honestly (failing tests/gates are reported, not hidden). **If a gate fails, do not start the next phase.**
6. Update `docs/PROGRESS.md`: tick items, add 3–5 lines (built / changed / open issues), log decisions and deviations.
7. Commit/tag (`git tag phase-N`) **only when the user asks**.

Keep `docs/PROGRESS.md` current *during* work, not just at the end — tick tasks as they finish, record blockers and deviations immediately.

## Keeping docs honest

- If implementation forces a deviation from a doc, note it in `docs/PROGRESS.md` (Decisions & deviations) and update the affected doc (ARD ADR / SPEC) in the same change.
- Phase 0 results go in `docs/meko-api-notes.md`; if an assumption fails, apply the PRD §11 fallback and record which ADR changed.
- `docs/METHODOLOGY.md` must state: Meko-side token handling, latency caveats (Meko calls only in B1/M), KB indexing delay, simulated approver rules, synthetic data.
