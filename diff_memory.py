"""
Show what changed in the memory store between two snapshots.

With no arguments, compares the two most recent snapshots of the current
memory store. Works offline: it only reads the files from snapshot_memory.py.

Usage:
    python diff_memory.py
    python diff_memory.py OLD.json NEW.json
"""

import difflib
import json
import sys
from pathlib import Path


SNAPSHOT_DIR = Path("outputs/snapshots")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_two() -> tuple[Path, Path]:
    store_id_path = Path(".memory_store_id")
    if not store_id_path.exists():
        raise SystemExit("Missing .memory_store_id. Run create_agent.py first.")
    store_id = store_id_path.read_text().strip()

    # Skip snapshots left over from earlier agents (other memory stores).
    paths = [
        p
        for p in sorted(SNAPSHOT_DIR.glob("*.json"))
        if load(p)["memory_store_id"] == store_id
    ]
    if len(paths) < 2:
        raise SystemExit(
            f"Need two snapshots of {store_id}, found {len(paths)}. "
            "Run snapshot_memory.py before and after a session."
        )
    return paths[-2], paths[-1]


def diff_lines(path: str, old: str, new: str) -> list[str]:
    return list(
        difflib.unified_diff(
            old.splitlines(),
            new.splitlines(),
            fromfile=f"{path} (before)",
            tofile=f"{path} (after)",
            lineterm="",
        )
    )


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 2:
        old_path, new_path = Path(args[0]), Path(args[1])
    elif not args:
        old_path, new_path = latest_two()
    else:
        raise SystemExit("Usage: python diff_memory.py [OLD.json NEW.json]")

    old = load(old_path)["memories"]
    new = load(new_path)["memories"]

    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    modified = sorted(p for p in old.keys() & new.keys() if old[p] != new[p])
    unchanged = len(old.keys() & new.keys()) - len(modified)

    print(f"Before: {old_path}\nAfter:  {new_path}")
    print(
        f"\n{len(added)} added, {len(modified)} modified, "
        f"{len(removed)} removed, {unchanged} unchanged"
    )
    for label, paths in (("+", added), ("~", modified), ("-", removed)):
        for path in paths:
            print(f"  {label} {path}")

    # Full line-by-line detail, added and removed files included.
    color = sys.stdout.isatty()
    for path in sorted(added + modified + removed):
        print("\n" + "=" * 60)
        for line in diff_lines(path, old.get(path, ""), new.get(path, "")):
            if color and line.startswith("+"):
                line = f"\033[32m{line}\033[0m"
            elif color and line.startswith("-"):
                line = f"\033[31m{line}\033[0m"
            print(line)


if __name__ == "__main__":
    main()
