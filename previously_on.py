"""
« Précédemment dans Plus belle la prod… » — stretch goal S8, the memory diff.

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
from rich.table import Table
from rich.text import Text

from inspect_memory import SNAPSHOT_DIR

NARRATION_PATH = Path("outputs/previously_on.txt")
NARRATOR_MODEL = "claude-opus-5-5"
SHOW_TITLE = "PLUS BELLE LA PROD"
EMPTY_RECAP = (
    "Précédemment dans Plus belle la prod… Rien n'a bougé dans la mémoire de "
    "Gérard. Pas une virgule, pas une réorg. Le calme avant la tempête ?"
)

NARRATOR_PROMPT = """\
Tu es la voix off du générique de « Plus belle la prod », un feuilleton qui se
passe dans une entreprise tech. Le personnage principal est Gérard, 25 ans de
maison, qui connaît tout le monde et déteste qu'on change ses process.

On te donne le diff de la mémoire de Gérard entre deux épisodes : souvenirs
ajoutés, modifiés, supprimés ou renommés. Raconte ce qui a changé comme le
résumé « Précédemment dans… » d'un feuilleton.

Règles :
- En français, trois ou quatre phrases dramatiques, pas plus.
- Commence exactement par « Précédemment dans Plus belle la prod… ».
- Termine par une question cliffhanger sur Gérard.
- N'utilise que les faits présents dans le diff : règles, dates, personnes,
  rôles. Cite les dates quand elles y figurent. N'invente aucun fait, aucun
  personnage, aucun incident absent du diff.
- Le drame vient du ton (institutions déchues, nouveaux régimes, cartes
  redistribuées), pas de faits ajoutés.
- Réponds uniquement par le texte du résumé : ni titre, ni guillemets, ni
  commentaire.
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
    console.rule(f"[bold]Diff mémoire {diff['before']} → {diff['after']}")
    if is_empty(diff):
        console.print("[dim](aucun changement)")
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
        console.print(f"[bold green]+ ajouté[/]    {m['path']}")
    for m in diff["modified"]:
        console.print(f"[bold yellow]~ modifié[/]   {m['path']}")
        show_patch(m["diff"])
    for m in diff["removed"]:
        console.print(f"[bold red]- supprimé[/]  {m['path']}")
    for m in diff["renamed"]:
        console.print(f"[bold cyan]> renommé[/]   {m['from']} → {m['to']}")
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
                    "Voici le diff de la mémoire de Gérard entre les deux "
                    "épisodes :\n\n<memory_diff>\n"
                    + json.dumps(diff, ensure_ascii=False, indent=2)
                    + "\n</memory_diff>"
                ),
            }
        ],
    )
    if response.stop_reason == "refusal":
        raise SystemExit("La voix off a refusé de lire ce texte (stop_reason=refusal).")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise SystemExit(f"Narration vide (stop_reason={response.stop_reason}).")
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


def wrap_french(text: str, width: int) -> str:
    """Wrap text ourselves so "?", "!", ":", ";" and "»" never start a line.

    Rich treats non-breaking spaces as break points, so the French space before
    those signs is protected with a placeholder during wrapping.
    """
    guard = "\x07"
    protected = re.sub(r" ([?!:;»])", guard + r"\1", text).replace("« ", "«" + guard)
    lines = textwrap.wrap(protected, width=max(width, 20), break_on_hyphens=False)
    return "\n".join(lines).replace(guard, " ")


# The narrator: a pixel-art Claude mascot drawn with full blocks. Each pixel
# is two characters wide so it looks square. "#" is body, "." is empty, "o"
# is an eye, "m" is the mouth; arms ("a") are drawn either level or raised.
MASCOT_COLOR = "#D97757"
MASCOT_EYE_COLOR = "#1F1E1D"
MASCOT_ROWS = [
    "............",  # raised arms go here
    "..########..",
    "..#o####o#..",
    "aa########aa",  # level arms
    "..###mm###..",
    "..########..",
    "..#.#..#.#..",
]
MASCOT_WIDTH = len(MASCOT_ROWS[0]) * 2
MASCOT_MIN_CONSOLE_WIDTH = 90


def mascot(mouth_open: bool = False, blink: bool = False, wave: bool = False) -> Text:
    """Render one frame of the narrator."""
    rows = [list(r) for r in MASCOT_ROWS]
    if wave:  # move the arms up one row
        for side in (0, 1, 10, 11):
            rows[3][side] = "."
            rows[2][side] = "a"
    out = Text()
    for r, row in enumerate(rows):
        for cell in row:
            if cell in "#a" or (cell == "m" and not mouth_open) or (cell == "o" and blink):
                out.append("██", style=MASCOT_COLOR)
            elif cell in "om":
                out.append("██", style=MASCOT_EYE_COLOR)
            else:
                out.append("  ")
        if r < len(rows) - 1:
            out.append("\n")
    return out


def with_narrator(panel: Panel, frame: Text | None) -> Table | Panel:
    if frame is None:
        return panel
    grid = Table.grid(padding=(0, 2))
    grid.add_column(width=MASCOT_WIDTH, vertical="middle")
    grid.add_column(ratio=1)
    grid.add_row(Align.center(frame), panel)
    return grid


def recap_panel(text: str, with_mascot: bool = False) -> Panel:
    inner_width = console.width - 12  # borders + horizontal padding
    if with_mascot:
        inner_width -= MASCOT_WIDTH + 2
    body = Text(
        wrap_french(text, inner_width), style="bold italic", justify="center", no_wrap=True
    )
    return Panel(
        Align.center(body, vertical="middle"),
        border_style="magenta",
        padding=(1, 4),
        title="[bold magenta]Précédemment dans…",
    )


def show_recap(text: str, pause: bool) -> None:
    if pause and sys.stdin.isatty():
        console.input("\n[bold magenta]🎵  Lance le générique… puis [Entrée][/] ")

    console.clear()
    console.print(Text(title_art(), style="bold magenta"), justify="center")

    narrator = console.width >= MASCOT_MIN_CONSOLE_WIDTH
    start = time.monotonic()

    def frame(shown_text: str, talking: bool, wave: bool = False) -> Table | Panel:
        panel = recap_panel(shown_text, with_mascot=narrator)
        if not narrator:
            return panel
        elapsed = time.monotonic() - start
        blink = elapsed % 3.2 < 0.15  # short blink every ~3 s
        last = shown_text[-1:]
        mouth_open = talking and last.isalnum() and int(elapsed / 0.09) % 2 == 0
        return with_narrator(panel, mascot(mouth_open=mouth_open, blink=blink, wave=wave))

    def pause_for(seconds: float, shown_text: str, wave: bool = False) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            live.update(frame(shown_text, talking=False, wave=wave))
            time.sleep(0.05)

    sentences = re.split(r"(?<=[.!?…]) +", text.strip())
    shown = ""
    with Live(frame("", talking=False), console=console, refresh_per_second=30) as live:
        pause_for(0.6, "", wave=True)  # the narrator greets the audience
        for i, sentence in enumerate(sentences):
            prefix = shown + (" " if shown else "")
            for j in range(1, len(sentence) + 1):
                live.update(frame(prefix + sentence[:j], talking=True))
                time.sleep(0.03)
            shown = prefix + sentence
            if i < len(sentences) - 1:
                pause_for(0.8, shown)
        pause_for(0.6, shown, wave=shown.rstrip().endswith("?"))  # cliffhanger shrug
        live.update(frame(shown, talking=False))
    console.print()


# --------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="« Précédemment dans Plus belle la prod… »")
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
        with console.status("La voix off s'éclaircit la gorge…"):
            text = narrate(diff)

    NARRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    NARRATION_PATH.write_text(text + "\n")
    show_recap(text, pause)


if __name__ == "__main__":
    main()
