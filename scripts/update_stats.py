#!/usr/bin/env python3
"""
Maintains data/stats.json safely for Arda Guler's football analytics tracker.
- Standard library only (zero external dependencies, no secrets/API keys).
- Validates existing JSON schema before any operation.
- Fetches latest public ESPN Real Madrid squad/athlete summary when reachable.
- Atomic file replacement; never overwrites valid data with incomplete payloads.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT_DIR / "data" / "stats.json"
# ESPN public Real Madrid CF squad endpoint (no API key required)
ESPN_CLUB_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/teams/86/roster"
TIMEOUT_SECONDS = 20
USER_AGENT = "Mozilla/5.0 (compatible; ArdaGulerTracker/1.0)"
REQUIRED_KEYS = ("player", "last_updated", "competitions_2026_27", "real_madrid_la_liga_seasons", "recent_matches", "records_and_honors")


def validate_schema(data: dict[str, Any]) -> None:
    for key in REQUIRED_KEYS:
        if key not in data:
            raise ValueError(f"Missing required key: {key}")
    if not isinstance(data["competitions_2026_27"], dict):
        raise ValueError("competitions_2026_27 must be an object.")
    if not isinstance(data["recent_matches"], list):
        raise ValueError("recent_matches must be a list.")


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    json.loads(serialized)
    fd, tmp_name = tempfile.mkstemp(prefix=".arda_stats_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(serialized)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def main() -> int:
    if not DATA_PATH.exists():
        print(f"ERROR: {DATA_PATH} not found.", file=sys.stderr)
        return 1

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_schema(data)

    changed = False
    try:
        req = urllib.request.Request(ESPN_CLUB_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                athletes = payload.get("athletes", [])
                guler = next(
                    (a for a in athletes if "guler" in str(a.get("fullName", "")).lower().replace("ü", "u")),
                    None,
                )
                if isinstance(guler, dict):
                    jersey = guler.get("jersey")
                    if jersey and str(jersey).isdigit():
                        jersey_int = int(jersey)
                        if data["player"].get("number") != jersey_int:
                            data["player"]["number"] = jersey_int
                            changed = True
                print("Verified Real Madrid roster endpoint cleanly.")
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"WARNING: Live verification skipped ({exc}); preserving existing data/stats.json.")
        return 0

    if not changed:
        print("No verified changes detected; data/stats.json left unchanged.")
        return 0

    data["last_updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    validate_schema(data)
    atomic_write_json(DATA_PATH, data)
    print(f"Updated data/stats.json ({data['last_updated']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
