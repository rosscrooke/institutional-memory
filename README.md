# Option 2 — Institutional Memory Agent

**Concept landed:** Memory & context engineering
**Tech:** [Claude Managed Agents](https://platform.claude.com/docs/en/managed-agents/overview) + the [Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
**Time:** 60 minutes
**Output:** An agent that visibly gets sharper across multiple sessions on the same domain.

## The pitch

Memory is the concept enterprise clients ask about most and understand least. Most people think it means "a vector database for documents." It doesn't — it means **the agent decides what to remember, what to forget, and what to update when it learns something new.**

You'll build an agent that runs two sessions on the same domain. Between the two sessions, the agent's memory persists. New information in session 2 contradicts session 1. The agent should reconcile, update, and answer better than it did the first time.

That's the demo: same question, two sessions, visibly sharper answer.

## Plus belle la prod: Gérard, 25 years at the company

Our take on the track. The substance stays the same (the agent spots a contradiction, updates its memory, answers better); the delivery changes.

- **Gérard** ([`create_agent.py`](./create_agent.py)): on first-name terms with everyone, names colleagues by first name, grumbles about a re-org ("Another re-org..."), then gives in and states the new rule with its effective date. He never presents the old process as still valid.
- **"Previously on..."** ([`previously_on.py`](./previously_on.py), stretch goal S8): a snapshot of the memory store is taken at the end of each session, the script computes the diff (added, modified, removed, renamed) and Claude narrates it as a soap-opera voice-over. The recap then opens in the browser ([`web/previously_on.html`](./web/previously_on.html)): Claude's mascot, dressed as an old gentleman, tells it on a film set, with a synthesized voice and subtitles.

**Design point (stretch goal S1).** The personality lives in the answers, never in the memory. Files under `/mnt/memory/` stay factual, dated and neutral (`Source:`, `Effective since:`, `Supersedes:`). If Gérard wrote his grudges there, he would pollute the memory of every following episode. Live proof: `python inspect_memory.py --full`.

### Demo run

```bash
python create_agent.py       # new agent + empty memory store (delete outputs/memory_snapshots/ if needed)
python run_session_1.py      # Gérard learns about the SRE buddy system; memory snapshot "s1"
python run_session_2.py      # the 2026-05-15 policy and the re-org; memory snapshot "s2"
python previously_on.py      # opens the film set: start the theme tune, then click ACTION
```

Safety nets: `python previously_on.py --dry-run` prints the diff without any API call, `--replay` opens the last saved recap again, `--no-browser` only writes `outputs/previously_on.html`. On the page: `R` replays, `M` mutes the voice, `?voice=Daniel` picks a voice.

Detailed plan: [`docs/plan-plus-belle-la-prod.md`](./docs/plan-plus-belle-la-prod.md).

## Setup (5 min)

You need a workspace API key on the Console (your hackathon team workspace).

```bash
cd 02-institutional-memory-agent
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
```

That's it. No infrastructure to spin up. Managed Agents handles the runtime.

## Pick a scenario card

Four cards in [`scenario-cards.md`](./scenario-cards.md). Each is a persona that benefits from memory across sessions. Pick one.

## Core build (25 min)

1. **Create the agent.** Run `python create_agent.py`. This creates a Managed Agent with the Memory tool enabled, a system prompt tuned to your scenario, and saves the agent ID to `.agent_id`.

2. **Run session 1.** Run `python run_session_1.py`. This:
   - Uploads the docs from `synthetic-data/round1/` via the Files API
   - Starts a session that asks the agent to read them and answer a baseline question
   - Captures the answer in `outputs/session1.txt`

3. **Run session 2.** Run `python run_session_2.py`. This:
   - Uploads `synthetic-data/round2/` (which contradicts or updates round 1)
   - Starts a *new* session against the *same* agent
   - Asks the same question
   - Captures the answer in `outputs/session2.txt`

4. **Compare.** Open both outputs. The session 2 answer should:
   - Acknowledge the conflict
   - Reflect the newer information
   - Reference what it learned in session 1 via its memory store

By minute 30 you have two sessions to compare and a clear "the agent learned something" moment.

## Stretch goals (20 min — pick at least one)

See [`stretch-goals.md`](./stretch-goals.md).

**Tier 1 — Make memory deliberate:**
- Add explicit memory instructions to the system prompt. Tell the agent what kinds of things to remember and what to ignore.
- Add a sub-agent that curates the memory store (the "memory curator" pattern).

**Tier 2 — Make memory resilient:**
- Adversarial test: feed it deliberately wrong information in session 2 and see if it spots the contradiction.
- Add a third session where you ask: "What have you learned?" and see what the agent says.

**Tier 3 — Make memory production-shaped:**
- Tie memory to a customer ID via metadata so the agent has per-tenant memory.
- Use Files API to attach growing document sets across multiple sessions and watch context grow.

## Two-minute demo

Side-by-side terminal windows:
- Left: session 1 answer
- Right: session 2 answer (same question, after memory + new context)

Read both out loud. Let the room see the agent's answer sharpen. Then open the memory store on the third terminal — show what the agent chose to remember.

## What's in this folder

```
02-institutional-memory-agent/
├── README.md                      (you are here)
├── scenario-cards.md
├── stretch-goals.md
├── requirements.txt
├── create_agent.py                (creates the Managed Agent with Memory tool)
├── run_session_1.py               (session 1 — uses round1 docs)
├── run_session_2.py               (session 2 — adds round2 docs, asks same question)
├── stretch_memory_curator.py      (stretch: curator sub-agent)
├── previously_on.py               (stretch S8: memory diff narrated as a soap-opera recap)
├── docs/plan-plus-belle-la-prod.md
└── synthetic-data/
    ├── round1/                    (initial context — onboarding handbook, policies, customer cases)
    └── round2/                    (updates and contradictions)
```
