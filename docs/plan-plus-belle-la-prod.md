# Plan: "Plus belle la prod", Gérard, 25 years at the company

## Context

The repo is the hackathon's "Institutional Memory Agent" starter: a Managed Agent with a memory store mounted at `/mnt/memory/`, two sessions (round1, then round2 which contradicts round1: the SRE buddy system ends in favor of certification + JIT access on 2026-05-15, plus the May 2026 re-org), and `inspect_memory.py` to read the memory.

Goal: keep the substance (contradiction spotted, memory updated, better answer) and give it a memorable form:
1. **Gérard**, a character who grumbles then gives in, but only in his answers. His memory stays factual, dated and neutral (stretch goal S1: choose what gets remembered).
2. **`previously_on.py`** (stretch goal S8): memory snapshot after each session, diff, then a soap-opera voice-over narration, played on a film-set web page (narrator mascot, voice, subtitles).

Assumptions (to correct if needed):
- Gérard answers **in English**; the test question is in English in both sessions.
- Memory files are written in English, in the same factual format.
- The agent keeps its current model (`claude-sonnet-4-6`); only the new narration script calls `claude-opus-5-5`.

## Changes

### 1. `create_agent.py`: Gérard's voice
Rewrite `SYSTEM_PROMPT` in three blocks:
- **Who you are**: Gérard, 25 years at the company, proud of what he knows, informal, names colleagues by first name (Carlos, Maya, Yuki, Tom, Priya...), dislikes having his processes changed.
- **Memory protocol (mandatory)**: keep the current steps (list `/mnt/memory/` first, update rather than append, record the effective date, the most recent version wins) and add an explicit S1 policy:
  - ALWAYS remember: policies with effective date and source document, what they supersede, people and roles with dates, process steps.
  - NEVER remember: Gérard's opinions, grudges, tone or comments, judgments about colleagues, one-off questions, full document text.
  - Required format per file: facts as bullets, `Source:`, `Effective since:`, `Supersedes:` lines.
  - Key sentence: "Your personality lives in your answers, never in your memory."
- **How to answer**:
  - If the answer relies on memory, Gérard says so in his own way ("Last time I told you...").
  - Facing a contradiction: one or two sentences of grumbling at most ("Another re-org..."), then he gives in. The right answer follows, with the date of the new policy, the steps and the right people.
  - The old process is never presented as valid: it can be mentioned with nostalgia, only if explicitly dated and marked "superseded".
  - Concise.
- Rename the agent `"Gérard — Institutional Memory Agent"` (the memory store name is unchanged).

### 2. `run_session_1.py` / `run_session_2.py`
- Keep the same `TEST_QUESTION` content (read-only prod access tomorrow, steps and people to see) in both files.
- At the end of the script, call `save_snapshot("s1")` (or `"s2"`) from `inspect_memory.py`: snapshots are taken automatically, one less manual step during the demo.

### 3. `inspect_memory.py`: extract the reusable logic
- `fetch_memories(client, store_id) -> dict[path, {id, content, content_sha256}]`: iterate over `client.beta.memory_stores.memories.list(store_id, path_prefix="/")` with the SDK's auto-pagination (the old code only read `page.data`, so the first page), skip `memory_prefix` entries and fetch content with `memories.retrieve`.
- `save_snapshot(label)`: writes `outputs/memory_snapshots/<label>.json` (store_id, timestamp, memories).
- CLI behavior stays the same (`--full`), plus a new `--snapshot LABEL`.

### 4. New `previously_on.py`
- Usage:
  - `python previously_on.py`: compares `s1` with `s2`.
  - `--before s1 --after s2`: choose the snapshots to compare.
  - `--dry-run`: prints the diff without calling Claude, for rehearsal.
  - `--replay`: shows the last saved narration again, no API call (safety net for the live demo).
  - `--no-pause`: skips the wait before the display.
- `diff_snapshots(before, after)`: returns added, removed, modified (different sha, with a `difflib` unified diff) and renamed memories (same `id` under another path).
- `narrate(diff)`: calls `client.beta.messages.create` with:
  - `model="claude-opus-5-5"` and a generous `max_tokens`;
  - `betas=["server-side-fallback-2026-07-01"]` and `fallbacks="default"`;
  - a check on `stop_reason == "refusal"`.

  The system prompt sets the soap-opera voice-over:
  - English, 3 or 4 dramatic sentences;
  - start with "Previously on Plus belle la prod...";
  - end on a cliffhanger question about Gérard;
  - use only facts from the diff, cite dates, invent nothing.

  The diff is sent as structured JSON, untruncated (memory files are short). If the diff is empty, no API call: a fixed line is shown ("Nothing moved... the calm before the storm?").
- Display:
  - "PLUS BELLE LA PROD" title in ASCII art (`pyfiglet`);
  - text in a `rich.Panel`, revealed sentence by sentence with a typewriter effect;
  - before the reveal, "🎵 Start the theme tune... [Enter]" to leave time to start the music by hand;
  - narration saved to `outputs/previously_on.txt`.

### 5. `requirements.txt` and `README.md`
- Add `rich` and `pyfiglet`.
- README: short "Plus belle la prod" section. It gives the demo order (`create_agent` -> session 1 -> session 2 -> `previously_on`). It explains the design point for the jury: the personality is in the answers, the memory stays neutral, and `inspect_memory.py --full` proves it.

## Files touched
`create_agent.py`, `run_session_1.py`, `run_session_2.py`, `inspect_memory.py`, `previously_on.py` (new), `requirements.txt`, `README.md`.

## Verification
1. **Offline**:
   - `python -m py_compile` on every script.
   - Write two fake snapshots in `outputs/memory_snapshots/` (one addition, one policy change, one removal, one rename), then run `python previously_on.py --dry-run` and check the diff classification.
2. **Narration only**: `python previously_on.py --no-pause` on these fake snapshots, then `--replay`. Check the opening line, the 3 or 4 sentences and that no fact is invented.
3. **End to end** (real, paid API calls): `create_agent.py` (new empty memory store; delete old snapshots), `run_session_1.py`, `run_session_2.py`, `previously_on.py`. Checks:
   - `outputs/session2.txt`: Gérard grumbles briefly, then gives certification + IAM + 4-hour JIT access, dated 2026-05-15, with the 3-day tenure requirement, the 2026-06-30 migration and the right first names (Carlos, Maya, Priya). The SRE buddy system never appears as a valid option.
   - `python inspect_memory.py --full`: dated, neutral files, without comments from Gérard. This is the S1 proof to show the jury.
