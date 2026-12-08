# Flightdeck — Project Concept (v2)

> **Shared memory turns N rediscoveries into one.**

> **Hackathon:** ContextCon: Remember Everything (HackerEarth × Yugabyte)
> **Primary theme:** Challenge 08 — Token Efficiency ("Do More With Fewer Tokens")
> **Secondary theme:** Challenge 02 — Agentic Support ("Never Solve It Twice")
> **Builder:** solo · **Budget:** zero (free tiers + Kaggle GPU) · **Deadline:** Jan 17, 2027, 11:59 PM PT (Jan 18, 1:29 PM IST)
> **Supersedes:** v1 (the precedent / entitlement-pipeline design). See section 12 for what changed and why.

---

## 1. One-line pitch

**During a flight-disruption crisis, AI support agents keep re-investigating the same fast-changing facts and workarounds. Flightdeck gives them one shared Meko memory: each fix is discovered once, approved by a human, reused by every agent, and expired when the situation changes. We measure exactly what *sharing* saves, at 2, 4 and 8 agents.**

## 2. The problem

**Disruption is where airline support matters most, and where AI support breaks down.**

- Industry surveys rank disruption as airlines' **largest customer-service gap** and executives' top customer-experience priority.
- In the 2026 Middle East airspace crisis, the biggest air-travel disruption since the pandemic, travel companies' crisis guidance **sent customers to human agents rather than AI**.

**Why AI agents fail here.** A crisis is fast-moving knowledge. Within hours:

- a partner airline starts accepting rebooked passengers;
- a rail-and-fly waiver is issued for certain routes;
- airport hotels fill up and an overflow hotel block is arranged;
- a waiver expires, or a route reopens.

This information arrives as **long, messy operations bulletins and partner notices**. The first agent facing a given situation has to investigate: search the documents, cross-check notices, test options. That costs many steps and many tokens.

**And then every other agent does it again.** Each agent session starts from scratch. It re-reads the same bulletins, rediscovers the same workaround and escalates the same question to the same specialist. With N agents, the same fix can be discovered up to N times. Answers drift apart, and outdated fixes keep being handed out after the situation has changed.

This is exactly what the two briefs describe:
- **Challenge 08:** agents *"re-read the same documents, and rediscover facts another agent already found"*.
- **Challenge 02:** *"the fix lives only in that one conversation… the next agent works it out from scratch"*.

## 3. Why this adds something new for Meko

Yugabyte has published strong results for Meko: up to ~90% fewer input tokens than sending full context, and leading accuracy on the LoCoMo memory benchmark. Those results mainly show the value of **focused retrieval**.

What has not been isolated is the value of **sharing itself**: how much collective memory saves compared with each agent having its own private memory, and how that changes as agents are added.

**Flightdeck's contribution:**
1. **An independent measurement of sharing.** The same agents, the same tickets, the same Meko infrastructure, with only *sharing* switched on or off.
2. **Scaling evidence.** Savings measured at 2, 4 and 8 agents.
3. **An honest look at the risk side of shared memory.** Stale fixes, and what human approval actually buys.
4. **An open, reproducible harness** that others, including Yugabyte, can re-run.

## 4. The scenario

A winter storm closes the hub of **Nimbus Air** *(fictional European carrier; placeholder name, verify no real airline uses it)*. Over the next hours:

- dozens of flights are cancelled;
- ops bulletins arrive every 20–40 minutes, each long and partly contradicting earlier ones;
- partner airlines issue acceptance notices for some routes;
- rail waivers, hotel overflow arrangements and meal-voucher rules appear and change;
- hundreds of passengers write in through chat and email, describing their situations in their own words (connections, partner airlines, families, special assistance, onward trains).

Passengers in similar situations need the same answer. Finding that answer the first time is real work.

## 5. The system

Modeled on how disruption desks actually work: many parallel frontline agents, backed by specialists.

| Role | What it does |
|---|---|
| **Frontline agents (N = 2, 4 or 8)** | Each handles passenger tickets end to end, with tools: booking lookup, flight availability, document search. Escalates when stuck |
| **Situation agent** | Reads each new ops bulletin and partner notice, and keeps the shared picture current: what's closed, which waivers are active, what changed |
| **Specialist agent** | Takes escalated cases and does the deep investigation (multi-step document search and option checks). Proposes the **fix** it finds |
| **Human supervisor** | Approves or rejects proposed fixes. Only approved fixes become durable shared learnings. Works from the dashboard, or from Claude Desktop connected to the same Meko datapack |

Each agent outputs a **structured resolution** (rebooking option, voucher or waiver code, hotel arrangement, compensation entitlement via a simple rules tool). The passenger reply is rendered from a template, so no LLM tokens are spent on prose.

## 6. What lives in shared memory

Three things, and nothing more:

1. **The situation.** Current crisis facts extracted from bulletins: read once, shared by all.
2. **Fixes.** Discovered workarounds ("Vienna connections → AeroAlpine via interline notice IN-14, effective 14:00"), saved as Meko learnings **after human approval**, then reused by every agent.
3. **Expiry.** When the situation changes (a waiver ends, a partner stops accepting, a route reopens), affected facts and fixes are marked **outdated**, so no agent hands out a dead answer.

### Meko usage map

| Meko construct | Flightdeck use |
|---|---|
| Knowledge base | Policy documents and the growing set of bulletins and partner notices, indexed once and searched, never re-read in full |
| `context_search` / `memory_search` | Agents search the situation, approved fixes and relevant document chunks before solving |
| Collective memory | The shared situation picture and approved fixes |
| Learnings + `memory_add` | Approved fixes saved as durable outcomes |
| Conversations | Passenger threads, so a passenger switching from chat to email never repeats their story |
| Decision traces | Which fix or fact each resolution reused, and who discovered it |
| `track_token_usage` | Token cost per turn, per agent, per trace |
| Artifacts | The benchmark report and the per-run results |
| Postgres in context | Bookings and flight availability as structured tables used alongside memory |

*(Exact Meko API names and capabilities are being confirmed. See section 11.)*

## 7. The experiment

### Setups (identical tickets, model and prompts; only context handling differs)

| Setup | What it is | What it isolates |
|---|---|---|
| **B0: the usual way** | No Meko. Agents receive full bulletins and policies; escalations pass full conversation histories | The baseline the brief asks for |
| **B1: private memory** | Same Meko setup, but **each agent can only see its own memory**. Nothing is shared | Retrieval and memory *without sharing* |
| **M: shared memory** | Full Flightdeck: shared situation, approved shared fixes, expiry | The value of collective memory |
| **M-auto** *(secondary)* | Like M, but fixes are saved **without** human approval | What human approval buys (Theme 2) |

### Runs
- **10 crisis scenarios** (seeds), about **60 tickets each**, with recurring situations.
- Run at **N = 4 frontline agents** for the main table, and at **N = 2, 4, 8** for the scaling chart.
- Same open model, temperature 0, for every benchmark run (on a Kaggle GPU). A faster hosted model is used only for the live demo.

### Fairness rules
- **The human-approval simulator may only approve or reject.** It never supplies a correct answer. The approval count is reported as human effort.
- Agents never see the ground truth. They see only what a real agent sees: free-text bulletins, notices, policies and passenger messages.
- Meko-side tokens (e.g. memory extraction) are reported separately if available, or stated as a limitation.

### Metrics
- **Theme 8 results table:** total tokens, tokens per ticket, LLM calls, latency, estimated cost, quality score.
- **Theme 2:** first-time vs repeat resolution (tokens, steps, time); the number of times each fix was rediscovered.
- **Quality,** scored by code against the scenario's true state:
  - **Correctness:** right option, code and arrangement.
  - **Consistency:** matching situations get the same answer.
  - **Staleness:** expired fixes handed out after a change.
  - **Reuse correctness:** before reusing any stored fix, an agent must check its explicit preconditions against the passenger ("apply or distinguish"). We report the **false-reuse rate** (wrong or outdated fix applied) and the **missed-reuse rate**. The scenarios include near-miss situations that look alike but need different answers, so wrong reuse is possible and measured.
- **Rigor:** paired per-seed comparisons with bootstrap 95% confidence intervals; cached vs uncached input tokens reported separately; latency split into LLM / Meko / tool time.
- **Stretch (gated):** a concurrency mode in simulated time, where agents work in parallel and the specialist leaves a **claim** in shared memory ("investigating this now"), so others wait for the answer instead of starting duplicate investigations at the same moment.

### The headline we expect to test (not assume)
> With private memory, each agent rediscovers each fix, so cost grows with N.
> With shared memory, each fix is discovered once, so **the B1 → M savings should grow as agents are added.**

If the data shows otherwise, we report that honestly.

## 8. The demo moments

1. **Hook.** One passenger, three channels, three different answers, during a storm.
2. **Rediscovery, visible.** In B1, agents 1, 2 and 3 each spend ~15 steps working out the same Vienna connection. In M, the specialist finds it once, the supervisor approves it, and agents 2 and 3 resolve the same case in 2 steps. The trace shows exactly which fix they reused and who found it.
3. **The situation changes.** The partner airline stops accepting passengers. The fix expires, and the next agent doesn't hand out a dead answer. In B1, stale answers keep going out.
4. **The scaling chart.** Cost per ticket at 2, 4 and 8 agents: B1 climbs, M stays flat. *"Shared memory turns N rediscoveries into one."*
5. **Proof.** A real trace in the Meko portal with per-turn token costs, then the results table.

## 9. Demo narrative (under 5 minutes)

| Time | Scene |
|---|---|
| 0:00–0:30 | Hook: the crisis, the inconsistent answers, why AI support fails in disruptions |
| 0:30–1:30 | The storm in the Storm Ops dashboard: tickets arriving, agents working, the live tokens-per-ticket line |
| 1:30–2:30 | Rediscovery vs reuse: B1 side by side with M on the same case, with the human approval moment |
| 2:30–3:15 | The situation changes, and the fix expires |
| 3:15–3:45 | A Meko portal trace with token cost per turn |
| 3:45–4:50 | Results table, scaling chart, quality and staleness, and one line on method |

## 10. Judging alignment

| Criterion | Weight | How Flightdeck earns it |
|---|---|---|
| Use of Meko | 30% | Knowledge, memory, learnings, conversations, traces, token tracking, artifacts and Postgres data each have a real job. Sharing itself is what's measured |
| Impact & usefulness | 25% | Disruption is airlines' largest service gap, and AI support currently fails in exactly this moment |
| Technical execution | 20% | Own framework-free agent runtime (every token attributable), a fair three-setup benchmark, mandatory applicability checks, objective scoring, bootstrap CIs, reproducible runs |
| Innovation | 15% | An independent measurement isolating **sharing** from retrieval, with scaling, staleness and **reuse correctness** (false reuse measured, not hidden) |
| Presentation | 10% | One crisis, one mechanism, one twist, one chart |

## 11. Assumptions to verify (before building)

1. Exact Meko API names and parameters: `context_search`, `memory_search`, `memory_add`, learnings, `track_token_usage`, traces, artifacts.
2. **The same agents can run with private-only memory vs shared memory** in Meko, so B1 and M differ only in sharing.
3. Memory items can carry metadata (e.g. `approved`, `outdated`, `situation_version`), and searches can filter by it.
4. State can be reset quickly between benchmark runs (a new datapack per run, or isolation by namespace).
5. Whether `track_token_usage` includes Meko's own internal model calls.
6. Free-tier limits, and how to get extra credits.

## 12. What changed from v1 and why

| v1 | v2 | Reason |
|---|---|---|
| The LLM computed compensation (a fixed lookup table) | Compensation is a simple tool; the LLM investigates messy, changing documents | Judges would ask why an LLM re-derives a table |
| Fixed relay pipeline (triage → rebooking → entitlement) | Parallel frontline agents + situation agent + specialist + human | Matches how real disruption desks work |
| Main comparison: full history vs Meko | Main comparison: **private memory vs shared memory**, scaled across N | Yugabyte already published the full-context result. Sharing is the gap |
| Simulated supervisor corrected answers using ground truth | Supervisor may only approve or reject; M-auto variant added | Removes a hidden quality advantage |
| Precedents, conflict detection, re-contact list, ablations, four baselines | Three shared things: situation, fixes, expiry | Fewer concepts; easier for judges to follow |

## 13. Out of scope

- Real airline data, bookings, payments or passenger data. All scenarios are synthetic and labelled as a simulation.
- Legal accuracy beyond a simple, documented compensation rule set (inspired by EU261; not legal advice).
- Benchmarking models. Every setup uses the same model; we measure context strategy, not model quality.
