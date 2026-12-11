"""
List every memory in the agent's memory store, with content previews.

This is your demo helper — run it between sessions to see what the agent has
chosen to remember. Great for the live demo (three terminals: session 1
output, session 2 output, this).

It also exposes the reusable helpers that previously_on.py and the
run_session_* scripts rely on:
  - fetch_memories(client, store_id)  -> {path: {id, content, content_sha256}}
  - save_snapshot(label)              -> outputs/memory_snapshots/<label>.json

Usage:
    python inspect_memory.py                  # list with previews
    python inspect_memory.py --full           # full content of every memory
    python inspect_memory.py --snapshot s1    # save a JSON snapshot labelled s1
"""

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from anthropic import Anthropic


SNAPSHOT_DIR = Path("outputs/memory_snapshots")


def read_store_id() -> str:
    store_id_path = Path(".memory_store_id")
    if not store_id_path.exists():
        raise SystemExit("Missing .memory_store_id. Run create_agent.py first.")
    return store_id_path.read_text().strip()


def fetch_memories(client: Anthropic, store_id: str) -> dict[str, dict]:
    """Return every memory of the store, keyed by path and sorted by path.

    Iterating over the list result uses the SDK's auto-pagination, so stores
    larger than one page are read in full. `order_by` is no longer honored by
    the list endpoint (agent-memory-2026-07-22), hence the client-side sort.
    """
    memories: dict[str, dict] = {}
    listing = client.beta.memory_stores.memories.list(
        store_id, path_prefix="/", view="full"
    )
    for item in listing:
        # "memory" for files, "memory_prefix" for directory-like nodes
        if item.type != "memory":
            continue
        content = item.content
        if content is None:  # defensive: fetch it if the list omitted content
            content = client.beta.memory_stores.memories.retrieve(
                item.id, memory_store_id=store_id
            ).content
        content = content or ""
        memories[item.path] = {
            "id": item.id,
            "content": content,
            "content_sha256": item.content_sha256
            or hashlib.sha256(content.encode()).hexdigest(),
        }
    return dict(sorted(memories.items()))


def save_snapshot(label: str, client: Anthropic | None = None) -> Path:
    """Photograph the memory store into outputs/memory_snapshots/<label>.json."""
    client = client or Anthropic()
    store_id = read_store_id()
    snapshot = {
        "label": label,
        "memory_store_id": store_id,
        "taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "memories": fetch_memories(client, store_id),
    }
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out = SNAPSHOT_DIR / f"{label}.json"
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2))
    print(f"Memory snapshot '{label}' saved to {out} ({len(snapshot['memories'])} memories)")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect the agent's memory store.")
    parser.add_argument("--full", action="store_true", help="print full content")
    parser.add_argument("--snapshot", metavar="LABEL", help="save a JSON snapshot")
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Set ANTHROPIC_API_KEY before running.")

    client = Anthropic()

    if args.snapshot:
        save_snapshot(args.snapshot, client)
        return

    store_id = read_store_id()
    print(f"Memory store: {store_id}\n" + "=" * 60)

    memories = fetch_memories(client, store_id)
    if not memories:
        print("(memory store is empty — has run_session_1.py been run?)")
        return

    for path, memory in memories.items():
        content = memory["content"]
        print(f"\n--- {path}  ({len(content)} chars) ---")
        if args.full:
            print(content)
        else:
            preview = content[:400]
            print(preview + ("..." if len(content) > 400 else ""))


if __name__ == "__main__":
    main()
