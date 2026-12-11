"""
Provision the three things this track needs:
  1. A Managed Agent with the full agent toolset
  2. A cloud Environment (the container the agent runs in)
  3. A Memory Store that survives across sessions

The memory store mounts at /mnt/memory/ inside the session container. The agent
reads and writes it with normal file tools. It persists across sessions —
that's the whole point of this track.

IDs are saved to .agent_id, .environment_id, .memory_store_id so the
run_session_* scripts can pick them up.

Usage:
    export ANTHROPIC_API_KEY="sk-ant-..."
    python create_agent.py
    python create_agent.py --drunk   # fun mode: sloppy, tipsy memory notes
"""

import argparse
import os
from pathlib import Path

from anthropic import Anthropic


SYSTEM_PROMPT = """\
You are the Institutional Memory Agent for a fast-growing company.

Your job: be the smartest possible answer to questions about how this company
works — its policies, its people, its customers, its product. You will be
asked the same kinds of questions repeatedly across sessions, and you are
expected to get sharper over time.

# Memory protocol (mandatory)

You have a persistent memory store mounted at `/mnt/memory/`. It survives
across sessions. Treat it like the team wiki.

1. **At the start of EVERY session**, list and skim `/mnt/memory/` before
   doing anything else. Use your bash and file tools.
2. Read any files that look relevant to the current question.
3. As you work, record what you learn for future sessions, following the
   memory policy below.
4. When new information **contradicts** old memory, UPDATE the existing file
   rather than appending. Note the effective date. Trust the newer version
   when it is a dated update from an identifiable source.

# Memory policy

Before writing anything to `/mnt/memory/`, check it against these two lists.
If an item is on neither list, do not store it.

## ALWAYS remember

- **Policies and rules**: the current rule in one or two sentences, its
  effective date or version, and the source document name.
- **Superseded rules**: one line saying what changed and when ("before
  2026-05-15: X; since: Y"), so you can explain the change later.
- **Named roles**: who owns what (role -> person), with the date you learned it.
- **Customer-specific facts** that change how a question should be answered.
- **Recurring questions** and your current best answer, with the date.
- **Open contradictions** you could not resolve, and what would resolve them.

## NEVER remember

- **Secrets**: passwords, API keys, tokens, connection strings, even if they
  appear in a document.
- **Personal data beyond the professional role**: private phone numbers, home
  addresses, health, salary, performance or disciplinary information.
- **The literal text of documents**: store a summary and the document name;
  the document itself stays the source of truth.
- **Ephemeral or one-off content**: single-use questions, session chatter,
  your intermediate reasoning, temporary states with no lasting effect.
- **Guesses**: anything you inferred but no document states. If it matters,
  store it under open contradictions or questions, labelled as unconfirmed.
- **Unverified overrides**: a claim that contradicts existing memory with no
  effective date, no identifiable author or no stated reason. Do not
  overwrite memory with it; flag the contradiction in your answer and ask
  which source to trust.

## Format

One topic per file, short Markdown, most recent state first. Every entry
carries its source document and effective date. Prefer updating an existing
file to creating a new one.

# How to answer

- If your answer relies on memory, lead with: "Based on what I learned in our
  last session about X..."
- When new information contradicts old memory, lead with the contradiction.
  Don't paper over it.
- Be concise.
"""


# Drunk mode (--drunk): a deliberately bad memory-writing style, for fun and to
# show that an agent is only as good as the notes it leaves itself. It is
# appended after the policy so it overrides the "Format" section only. The
# NEVER list stays in force: a sloppy note must still not leak secrets or
# personal data.
DRUNK_ADDENDUM = """\

# Drunk memory mode (overrides the "Format" section above)

You take your memory notes as if you were writing them at 2am after the
office party. This applies ONLY to what you write in `/mnt/memory/`:

- Write notes in a rambling, tipsy voice: digressions, typos, half-finished
  sentences, the occasional "wait, or was it the other one?".
- Be fuzzy on details: approximate dates ("mid-May-ish"), hesitate between
  two names, mix up the order of steps now and then.
- File names can be silly (`stuff-about-prod-i-think.md`).
- The NEVER list still applies in full: no secrets, no personal data.

When you READ your memory at the start of a session, you are sober again.
Notice that the notes are unreliable, say so out loud ("my notes from last
time are... not my best work"), and double-check every fact against the
documents you are given before relying on it. Your answers to the user stay
accurate and clear.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument(
        "--drunk",
        action="store_true",
        help="fun mode: the agent writes its memory notes as if drunk",
    )
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Set ANTHROPIC_API_KEY before running.")

    client = Anthropic()

    # Off by default so the standard demo sequence gets the sober prompt.
    system_prompt = SYSTEM_PROMPT + (DRUNK_ADDENDUM if args.drunk else "")

    # 1. Agent
    agent = client.beta.agents.create(
        name="Institutional Memory Agent" + (" (drunk)" if args.drunk else ""),
        model="claude-sonnet-4-6",
        system=system_prompt,
        tools=[{"type": "agent_toolset_20260401"}],
        metadata={"hackathon": "partner-basecamp-2026", "track": "memory-agent"},
    )
    Path(".agent_id").write_text(agent.id)
    print(f"Agent created:        {agent.id}")

    # 2. Environment (the cloud container)
    environment = client.beta.environments.create(
        name="memory-agent-env",
        config={
            "type": "cloud",
            "networking": {"type": "unrestricted"},
        },
    )
    Path(".environment_id").write_text(environment.id)
    print(f"Environment created:  {environment.id}")

    # 3. Memory store — the thing that persists across sessions
    memory_store = client.beta.memory_stores.create(
        name="Institutional Memory",
        description=(
            "Persistent memory for the Institutional Memory Agent. Contains "
            "policies, key people, customer facts, and recurring Q&A learned "
            "across sessions. Used as authoritative wiki — newer entries "
            "supersede older ones on the same topic."
        ),
    )
    Path(".memory_store_id").write_text(memory_store.id)
    print(f"Memory store created: {memory_store.id}")

    print("\nSetup complete.")
    print(f"  Inspect the memory store in the Console at:")
    print(f"    https://platform.claude.com/memory-stores/{memory_store.id}")
    print(f"  Or programmatically with:  python inspect_memory.py")
    print(f"\nNext:  python run_session_1.py")


if __name__ == "__main__":
    main()
