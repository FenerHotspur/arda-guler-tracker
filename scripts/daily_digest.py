#!/usr/bin/env python3
"""Generate a deterministic daily football digest from verified local JSON archives.

Never invents live statistics or unverified historical claims.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    now = dt.datetime.now(dt.timezone.utc)
    day_of_year = now.timetuple().tm_yday

    archive = json.loads((ROOT / "data" / "football_heritage_archive.json").read_text(encoding="utf-8"))
    stats = json.loads((ROOT / "data" / "stats.json").read_text(encoding="utf-8"))

    profiles = archive.get("profiles", [])
    collections = {c["id"]: c for c in archive.get("collections", [])}
    featured = profiles[day_of_year % len(profiles)] if profiles else None
    col = collections.get(featured.get("collection"), {}) if featured else {}

    recent = stats.get("recent_matches", [])
    latest_match = recent[0] if recent else None

    digest = {
        "schema_version": "1.0",
        "generated_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "utc_date": now.date().isoformat(),
        "utc_day_of_year": day_of_year,
        "source_policy": "Derived solely from verified repository archives (data/football_heritage_archive.json and data/stats.json). No fabricated live stats.",
        "football_legend_of_the_day": {
            "id": featured.get("id"),
            "name": featured.get("name"),
            "collection": featured.get("collection"),
            "collection_en": col.get("en"),
            "collection_tr": col.get("tr"),
            "period": featured.get("period"),
            "role": featured.get("role"),
            "source_url": featured.get("source_url"),
            "summary_en": featured.get("summary_en"),
            "summary_tr": featured.get("summary_tr"),
        } if featured else None,
        "arda_latest_verified": {
            "stats_updated_at": stats.get("last_updated") or stats.get("updated_at") or "unknown",
            "latest_match": latest_match,
        },
    }

    out = ROOT / "data" / "daily_digest.json"
    out.write_text(json.dumps(digest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK daily_digest.json generated for {digest['utc_date']} (featured: {featured['name'] if featured else 'none'})")


if __name__ == "__main__":
    main()
