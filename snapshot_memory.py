"""
Save the current content of the memory store to a local JSON file.

Run it between sessions, then compare two snapshots with diff_memory.py.
Snapshots go to outputs/snapshots/ (ignored by git).

Usage:
    python snapshot_memory.py
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from anthropic import Anthropic


SNAPSHOT_DIR = Path("outputs/snapshots")


def read_memories(client: Anthropic, store_id: str) -> dict[str, str]:
    """Return {path: content} for every memory in the store."""
    memories = {}
    # Iterating the page object (not page.data) follows pagination.
    for item in client.beta.memory_stores.memories.list(store_id, path_prefix="/"):
        if item.type != "memory":
            continue
        retrieved = client.beta.memory_stores.memories.retrieve(
            item.id, memory_store_id=store_id
        )
        memories[item.path] = retrieved.content or ""
    return memories


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Set ANTHROPIC_API_KEY before running.")

    store_id_path = Path(".memory_store_id")
    if not store_id_path.exists():
        raise SystemExit("Missing .memory_store_id. Run create_agent.py first.")
    store_id = store_id_path.read_text().strip()

    memories = read_memories(Anthropic(), store_id)

    taken_at = datetime.now(timezone.utc)
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    # The timestamp makes file names sort in chronological order.
    out = SNAPSHOT_DIR / f"{taken_at:%Y%m%dT%H%M%S%fZ}.json"
    out.write_text(
        json.dumps(
            {
                "memory_store_id": store_id,
                "taken_at": taken_at.isoformat(),
                "memories": memories,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Saved {len(memories)} memories to {out}")


if __name__ == "__main__":
    main()
