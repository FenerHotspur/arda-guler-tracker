#!/usr/bin/env python3
"""Validate data/football_heritage_archive.json integrity."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    p = ROOT / "data" / "football_heritage_archive.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    cols = {c["id"] for c in d.get("collections", [])}
    assert len(cols) == 7, f"Expected 7 collections, got {len(cols)}"
    seen = set()
    used = set()
    for prof in d.get("profiles", []):
        pid = prof.get("id")
        assert pid and pid not in seen, f"Invalid/duplicate id: {pid}"
        seen.add(pid)
        assert prof.get("collection") in cols, f"Unknown collection for {pid}"
        used.add(prof["collection"])
        assert str(prof.get("source_url", "")).startswith("https://"), f"Non-HTTPS source for {pid}"
    missing = cols - used
    assert not missing, f"Empty collections: {missing}"
    print(f"OK football_heritage_archive.json: {len(cols)} collections, {len(seen)} verified profiles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
