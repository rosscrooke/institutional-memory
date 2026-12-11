"""
"Previously on Plus belle la prod..." — stretch goal S8, the memory diff.

Compares two snapshots of the memory store (taken automatically at the end of
run_session_1.py and run_session_2.py, or by hand with
`python inspect_memory.py --snapshot LABEL`), computes what was added,
modified, removed or renamed, and has Claude narrate it like the voice-over of
a soap-opera recap. Then it shows the recap big in the terminal.

Start the theme tune by hand when the script asks for it.

Usage:
    python previously_on.py                     # s1 -> s2, narrated
    python previously_on.py --before s1 --after s2
    python previously_on.py --dry-run           # show the diff, no API call
    python previously_on.py --replay            # replay the last recap, no API call
    python previously_on.py --no-pause          # don't wait for the theme tune
"""

import argparse
import difflib
import json
import os
import re
import sys
import textwrap
import time
from pathlib import Path

from rich.align import Align
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.text import Text

from inspect_memory import SNAPSHOT_DIR

NARRATION_PATH = Path("outputs/previously_on.txt")
NARRATOR_MODEL = "claude-opus-5-5"
SHOW_TITLE = "PLUS BELLE LA PROD"
EMPTY_RECAP = (
    "Previously on Plus belle la prod... Nothing moved in Gérard's memory. "
    "Not a comma, not a re-org. The calm before the storm?"
)

NARRATOR_PROMPT = """\
You are the opening voice-over of "Plus belle la prod", a soap opera set in a
tech company. The main character is Gérard, 25 years at the company, who knows
everyone and hates having his processes changed.

You get the diff of Gérard's memory between two episodes: memories added,
modified, removed or renamed. Tell what changed like the "Previously on..."
recap of a soap opera.

Rules:
- In English, three or four dramatic sentences, no more.
- Start exactly with "Previously on Plus belle la prod...".
- End with a cliffhanger question about Gérard.
- Only use facts present in the diff: rules, dates, people, roles. Cite the
  dates when they appear. Do not invent any fact, character or incident that
  is absent from the diff.
- The drama comes from the tone (fallen institutions, new regimes, cards
  reshuffled), not from added facts.
- Reply with the recap text only: no title, no quotes, no commentary.
"""

console = Console()


# --------------------------------------------------------------------------
# Snapshots and diff
# --------------------------------------------------------------------------


def load_snapshot(label: str) -> dict:
    path = SNAPSHOT_DIR / f"{label}.json"
    if not path.exists():
        raise SystemExit(
            f"Missing snapshot {path}. Run the sessions first, or take one with "
            f"`python inspect_memory.py --snapshot {label}`."
        )
    return json.loads(path.read_text())


def _unified_diff(before: str, after: str, from_path: str, to_path: str) -> str:
    return "\n".join(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=from_path,
            tofile=to_path,
            lineterm="",
        )
    )


def diff_snapshots(before: dict, after: dict) -> dict:
    """Classify memories as added, modified, removed or renamed.

    A memory keeps its ID when its path changes, so a renamed memory is one
    whose ID appears in both snapshots under different paths.
    """
    old = before["memories"]
    new = after["memories"]
    old_path_by_id = {m["id"]: path for path, m in old.items()}
    new_path_by_id = {m["id"]: path for path, m in new.items()}

    renamed = []
    seen_old: set[str] = set()
    seen_new: set[str] = set()
    for memory_id, old_path in old_path_by_id.items():
        new_path = new_path_by_id.get(memory_id)
        if new_path is None or new_path == old_path:
            continue
        before_content = old[old_path]["content"]
        after_content = new[new_path]["content"]
        renamed.append(
            {
                "from": old_path,
                "to": new_path,
                "diff": _unified_diff(before_content, after_content, old_path, new_path)
                if before_content != after_content
                else "",
            }
        )
        seen_old.add(old_path)
        seen_new.add(new_path)

    added = [
        {"path": path, "content": m["content"]}
        for path, m in new.items()
        if path not in old and path not in seen_new
    ]
    removed = [
        {"path": path, "content": m["content"]}
        for path, m in old.items()
        if path not in new and path not in seen_old
    ]
    modified = [
        {
            "path": path,
            "diff": _unified_diff(old[path]["content"], m["content"], path, path),
        }
        for path, m in new.items()
        if path in old
        and path not in seen_new
        and old[path]["content_sha256"] != m["content_sha256"]
    ]

    return {
        "before": before.get("label"),
        "after": after.get("label"),
        "added": added,
        "modified": modified,
        "removed": removed,
        "renamed": renamed,
    }


def is_empty(diff: dict) -> bool:
    return not any(diff[key] for key in ("added", "modified", "removed", "renamed"))


def print_diff(diff: dict) -> None:
    console.rule(f"[bold]Memory diff {diff['before']} → {diff['after']}")
    if is_empty(diff):
        console.print("[dim](no changes)")
        return

    def show_patch(patch: str) -> None:
        for line in patch.splitlines():
            style = (
                "green" if line.startswith("+") and not line.startswith("+++")
                else "red" if line.startswith("-") and not line.startswith("---")
                else "dim"
            )
            console.print(Text("    " + line, style=style))

    for m in diff["added"]:
        console.print(f"[bold green]+ added[/]     {m['path']}")
    for m in diff["modified"]:
        console.print(f"[bold yellow]~ modified[/]  {m['path']}")
        show_patch(m["diff"])
    for m in diff["removed"]:
        console.print(f"[bold red]- removed[/]   {m['path']}")
    for m in diff["renamed"]:
        console.print(f"[bold cyan]> renamed[/]   {m['from']} → {m['to']}")
        if m["diff"]:
            show_patch(m["diff"])


# --------------------------------------------------------------------------
# Narration
# --------------------------------------------------------------------------


def narrate(diff: dict) -> str:
    from anthropic import Anthropic

    client = Anthropic()
    response = client.beta.messages.create(
        model=NARRATOR_MODEL,
        max_tokens=8000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=NARRATOR_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    "Here is the diff of Gérard's memory between the two "
                    "episodes:\n\n<memory_diff>\n"
                    + json.dumps(diff, ensure_ascii=False, indent=2)
                    + "\n</memory_diff>"
                ),
            }
        ],
    )
    if response.stop_reason == "refusal":
        raise SystemExit("The narrator refused to read this text (stop_reason=refusal).")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise SystemExit(f"Empty narration (stop_reason={response.stop_reason}).")
    return text


# --------------------------------------------------------------------------
# Big display
# --------------------------------------------------------------------------


def title_art() -> str:
    try:
        import pyfiglet

        return pyfiglet.figlet_format(SHOW_TITLE, font="standard", width=console.width)
    except ImportError:
        return f"★  {SHOW_TITLE}  ★"


def wrap_text(text: str, width: int) -> str:
    """Wrap text ourselves so Rich renders the centered panel line by line."""
    return "\n".join(textwrap.wrap(text, width=max(width, 20)))


def recap_panel(text: str) -> Panel:
    inner_width = console.width - 12  # borders + horizontal padding
    body = Text(
        wrap_text(text, inner_width), style="bold italic", justify="center", no_wrap=True
    )
    return Panel(
        Align.center(body, vertical="middle"),
        border_style="magenta",
        padding=(1, 4),
        title="[bold magenta]Previously on...",
    )


def show_recap(text: str, pause: bool) -> None:
    if pause and sys.stdin.isatty():
        console.input("\n[bold magenta]🎵  Start the theme tune... then [Enter][/] ")

    console.clear()
    console.print(Text(title_art(), style="bold magenta"), justify="center")

    sentences = re.split(r"(?<=[.!?…]) +", text.strip())
    shown = ""
    with Live(recap_panel(""), console=console, refresh_per_second=30) as live:
        for i, sentence in enumerate(sentences):
            prefix = shown + (" " if shown else "")
            for j in range(1, len(sentence) + 1):
                live.update(recap_panel(prefix + sentence[:j]))
                time.sleep(0.03)
            shown = prefix + sentence
            if i < len(sentences) - 1:
                time.sleep(0.8)
    console.print()


# --------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Previously on Plus belle la prod...")
    parser.add_argument("--before", default="s1", help="label of the older snapshot")
    parser.add_argument("--after", default="s2", help="label of the newer snapshot")
    parser.add_argument("--dry-run", action="store_true", help="show the diff only")
    parser.add_argument("--replay", action="store_true", help="replay the last recap")
    parser.add_argument("--no-pause", action="store_true", help="don't wait for the theme tune")
    args = parser.parse_args()
    pause = not args.no_pause

    if args.replay:
        if not NARRATION_PATH.exists():
            raise SystemExit(f"Nothing to replay: {NARRATION_PATH} doesn't exist yet.")
        show_recap(NARRATION_PATH.read_text().strip(), pause)
        return

    diff = diff_snapshots(load_snapshot(args.before), load_snapshot(args.after))

    if args.dry_run:
        print_diff(diff)
        return

    if is_empty(diff):
        text = EMPTY_RECAP
    else:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            console.print("[dim]ANTHROPIC_API_KEY unset: relying on another credential source.")
        with console.status("The narrator clears their throat..."):
            text = narrate(diff)

    NARRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    NARRATION_PATH.write_text(text + "\n")
    show_recap(text, pause)


if __name__ == "__main__":
    main()
