# CLAUDE.md

Hackathon starter "Institutional Memory Agent" (Claude Managed Agents + memory store), dressed up as a soap opera: **"Plus belle la prod"**. The agent is called Gérard, he has been at the company for 25 years, he grumbles when processes change, then gives in and provides the right answer. The reference plan is in [docs/plan-plus-belle-la-prod.md](docs/plan-plus-belle-la-prod.md).

## Commands

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."   # or `ant auth login`

python create_agent.py          # creates agent + environment + memory store (IDs in .agent_id, .environment_id, .memory_store_id)
python run_session_1.py         # round1 docs, answer in outputs/session1.txt, memory snapshot "s1"
python run_session_2.py         # round2 docs (contradictions), outputs/session2.txt, memory snapshot "s2"
python previously_on.py         # s1 -> s2 diff narrated as a soap-opera voice-over
python inspect_memory.py --full # raw memory content
```

`previously_on.py` options: `--before s1 --after s2`, `--dry-run` (diff without API call), `--replay` (shows `outputs/previously_on.txt` again), `--no-pause` (the page starts without the clapperboard), `--no-browser` (writes the page without opening it).

Offline check: `python -m py_compile *.py`, then `python previously_on.py --dry-run` on hand-written snapshots in `outputs/memory_snapshots/`.

## Architecture

- `create_agent.py`: Gérard's system prompt (`SYSTEM_PROMPT`) and provisioning. **Every run creates a new agent and an empty memory store** and overwrites the ID files: delete `outputs/memory_snapshots/` afterwards.
- `run_session_1.py` / `run_session_2.py`: same `TEST_QUESTION` in both files (keep them identical), documents inlined in the message, event streaming, memory snapshot at the end of the session.
- `inspect_memory.py`: inspection CLI and reusable functions `fetch_memories(client, store_id)` and `save_snapshot(label)`.
- `previously_on.py`: `diff_snapshots()` (added, removed, modified, renamed), `narrate()` (Messages API), `render_page()` copies `web/previously_on.html` to `outputs/previously_on.html` with the recap injected between the `/*RECAP*/ ... /*END_RECAP*/` markers, then opens it in the browser.
- `web/previously_on.html`: self-contained film-set page (no network): Claude's pixel mascot as an old gentleman, Web Speech voice with subtitles, clapperboard before the start.
- `stretch_memory_curator.py`: stretch goal S2, unmodified. `memory_backend.py`: deprecated, do not use.
- `synthetic-data/round1` then `round2`: round2 replaces the SRE buddy system with certification + JIT access (effective 2026-05-15) and describes the May 2026 re-org.

## Design rules (keep them)

- **The personality lives in the answers, never in the memory.** Files under `/mnt/memory/` stay factual, dated, neutral, in English, with the `Source:`, `Effective since:`, `Supersedes:` lines. No opinion, grudge or comment from Gérard in the memory (stretch goal S1). This is the core argument for the jury.
- Facing a contradiction, Gérard grumbles briefly (one or two sentences), then gives the new dated rule. He never presents the old process as valid.
- The narration must only use facts from the diff: no invention.
- Everything in the repository is in English: user-facing text, prompts, memory, code and comments. The proper nouns "Plus belle la prod" and "Gérard" stay as they are.

## API and models

- Memory stores: `client.beta.memory_stores.*`. The SDK (`anthropic>=0.116.0`) sends the `agent-memory-2026-07-22` header itself: do not add `managed-agents-2026-04-01` on these calls (400). `order_by` is no longer honored by list: sort client-side. Iterate over the result of `list()` (auto-pagination) rather than over `page.data`.
- The agent runs on `claude-sonnet-4-6` (the starter's original choice). The narration calls `claude-opus-5-5` via `client.beta.messages.create` with `fallbacks="default"` (beta `server-side-fallback-2026-07-01`); check `stop_reason == "refusal"`.

## Precautions

- `create_agent.py`, `run_session_*.py` and `previously_on.py` (except `--dry-run` and `--replay`) make paid API calls: ask before running them.
- Do not commit `.agent_id`, `.environment_id`, `.memory_store_id`, `.curator_agent_id` or `outputs/`.
