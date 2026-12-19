#!/usr/bin/env python3
"""
Autonomous Data & Operations Engine for Arda Guler Tracker.

Pipeline: FETCH -> NORMALIZE -> VALIDATE -> RECONCILE -> SAVE -> STATUS/LOG
- Standard library only (zero required external dependencies, no secrets in code).
- Optional env var FOOTBALL_DATA_API_KEY supported if configured as a GitHub Secret.
- Preserves all historical seasons and never overwrites valid data with empty/failed payloads.
- Atomic writes for data/stats.json, data/update_status.json, and bounded data/update_log.json.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
STATS_PATH = DATA_DIR / "stats.json"
STATUS_PATH = DATA_DIR / "update_status.json"
LOG_PATH = DATA_DIR / "update_log.json"

ESPN_ROSTER_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/teams/86/roster"
ESPN_SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/teams/86/schedule"
ESPN_SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/summary?event={event_id}"

TIMEOUT_SECONDS = 20
MAX_RETRIES = 2
MAX_LOG_ENTRIES = 30
MAX_MATCH_SUMMARIES_PER_RUN = 5
USER_AGENT = "Mozilla/5.0 (compatible; ArdaGulerTracker/2.0)"

REQUIRED_KEYS = (
    "player",
    "last_updated",
    "competitions_2026_27",
    "real_madrid_la_liga_seasons",
    "recent_matches",
    "records_and_honors",
)


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_today() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def normalize_name(name: str) -> str:
    return (
        str(name)
        .lower()
        .replace("ü", "u")
        .replace("ğ", "g")
        .replace("ş", "s")
        .replace("ı", "i")
        .replace("ö", "o")
        .replace("ç", "c")
    )


def fetch_json(url: str, headers: dict[str, str] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    last_err: str | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                if resp.status == 200:
                    raw = resp.read().decode("utf-8")
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed, None
                    last_err = "Unexpected non-object JSON payload"
                elif resp.status == 429:
                    last_err = "HTTP 429 rate limit reached"
                else:
                    last_err = f"HTTP {resp.status}"
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
        if attempt < MAX_RETRIES:
            time.sleep(1.5 * (attempt + 1))
    return None, last_err


def validate_stats_schema(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ValueError("Root stats payload must be a JSON object.")
    for key in REQUIRED_KEYS:
        if key not in data:
            raise ValueError(f"Missing required key: {key}")
    if not isinstance(data["player"], dict) or not data["player"].get("name"):
        raise ValueError("Invalid player object.")
    if not isinstance(data["competitions_2026_27"], dict):
        raise ValueError("competitions_2026_27 must be an object.")
    if not isinstance(data["real_madrid_la_liga_seasons"], list) or len(data["real_madrid_la_liga_seasons"]) == 0:
        raise ValueError("real_madrid_la_liga_seasons must be a non-empty list.")
    if not isinstance(data["recent_matches"], list):
        raise ValueError("recent_matches must be a list.")

    # Numeric range sanity checks
    ll = data["competitions_2026_27"].get("la_liga")
    if isinstance(ll, dict):
        for fld in ("apps", "minutes", "goals", "assists"):
            val = ll.get(fld)
            if val is not None and (not isinstance(val, (int, float)) or val < 0):
                raise ValueError(f"Invalid negative/non-numeric la_liga.{fld}: {val}")
        pct = ll.get("pass_pct")
        if pct is not None and not (0 <= pct <= 100):
            raise ValueError(f"Invalid la_liga.pass_pct: {pct}")

    for m in data["recent_matches"]:
        if not isinstance(m, dict):
            raise ValueError("Each recent_matches entry must be an object.")
        mins = m.get("minutes")
        if mins is not None and not (0 <= mins <= 135):
            raise ValueError(f"Invalid match minutes ({mins}) for {m.get('opponent')}")
        for fld in ("goals", "assists"):
            v = m.get(fld)
            if v is not None and v < 0:
                raise ValueError(f"Negative match {fld} for {m.get('opponent')}")


def atomic_write_json(path: Path, payload: Any) -> None:
    serialized = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    json.loads(serialized)  # Verify round-trip JSON integrity before replacing
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=".tmp", dir=str(path.parent))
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


def match_key(m: dict[str, Any]) -> str:
    if m.get("event_id"):
        return f"espn:{m['event_id']}"
    date_str = str(m.get("date", "")).strip()
    opp = normalize_name(m.get("opponent", "")).strip()
    comp = normalize_name(m.get("competition", "")).strip()
    return f"{date_str}|{opp}|{comp}"


def recompute_card_estimate(data: dict[str, Any]) -> None:
    ll = data.get("competitions_2026_27", {}).get("la_liga")
    if not isinstance(ll, dict) or not ll.get("minutes"):
        return
    if ll.get("shots") in (None, 0) or ll.get("pass_pct") is None:
        return
    mins90 = ll["minutes"] / 90.0
    ch_p90 = (ll.get("chances_created") or 0) / mins90
    dr_p90 = (ll.get("dribbles_completed") or 0) / mins90
    ga_p90 = ((ll.get("goals") or 0) + (ll.get("assists") or 0)) / mins90
    sot_pct = ((ll.get("shots_on_target") or 0) / ll["shots"]) * 100.0
    card_p90 = ((ll.get("yellow_cards") or 0) + (ll.get("red_cards") or 0) * 2) / mins90

    def clamp(x: float, lo: int = 60, hi: int = 96) -> int:
        return int(round(max(lo, min(hi, x))))

    scores = {
        "PAS": clamp(ll["pass_pct"]),
        "CRE": clamp(62 + ch_p90 * 7.0),
        "DRI": clamp(68 + dr_p90 * 11.0),
        "SHO": clamp(55 + sot_pct * 0.45 + ((ll.get("goals") or 0) / mins90) * 18.0),
        "IMP": clamp(64 + ga_p90 * 24.0),
        "DSC": clamp(95 - card_p90 * 40.0),
    }
    data["player_card_estimate"] = {
        "disclaimer": (
            f"Independent project-generated analytical estimate based solely on verified "
            f"2026–27 La Liga stats ({ll['minutes']:,} min). NOT an official EA Sports FC or FIFA rating."
        ),
        "overall": int(round(sum(scores.values()) / len(scores))),
        "season": "2026–27 La Liga",
        "attributes": [
            {"code": "PAS", "label": "Passing", "score": scores["PAS"], "formula": f"Direct pass completion ({ll['pass_pct']}%)"},
            {"code": "CRE", "label": "Creation", "score": scores["CRE"], "formula": f"Scaled from {ch_p90:.2f} chances created/90"},
            {"code": "DRI", "label": "Dribbling", "score": scores["DRI"], "formula": f"Scaled from {dr_p90:.2f} dribbles completed/90"},
            {"code": "SHO", "label": "Shooting", "score": scores["SHO"], "formula": f"SOT% ({sot_pct:.1f}%) + goals/90 ({(ll.get('goals') or 0)/mins90:.2f})"},
            {"code": "IMP", "label": "Output", "score": scores["IMP"], "formula": f"Scaled from {ga_p90:.2f} G+A/90"},
            {"code": "DSC", "label": "Discipline", "score": scores["DSC"], "formula": f"95 minus card rate ({card_p90:.2f}/90)"},
        ],
    }


def extract_guler_from_roster(payload: dict[str, Any]) -> dict[str, Any] | None:
    athletes = payload.get("athletes", [])
    if not isinstance(athletes, list):
        return None
    for athlete in athletes:
        if isinstance(athlete, dict) and "guler" in normalize_name(athlete.get("fullName", "")):
            return athlete
    return None


def extract_completed_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    events = payload.get("events", [])
    if not isinstance(events, list):
        return []
    completed: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        comps = ev.get("competitions", [])
        if not comps:
            continue
        status = comps[0].get("status", {}).get("type", {})
        if status.get("completed") is True and str(status.get("name", "")).upper() not in ("STATUS_POSTPONED", "STATUS_CANCELED"):
            completed.append(ev)
    return completed


def extract_guler_participation(summary_payload: dict[str, Any], event: dict[str, Any]) -> dict[str, Any] | None:
    box = summary_payload.get("boxscore", {})
    players_groups = box.get("players", [])
    if not isinstance(players_groups, list):
        return None
    for team_block in players_groups:
        stat_groups = team_block.get("statistics", []) if isinstance(team_block, dict) else []
        for sg in stat_groups:
            athletes = sg.get("athletes", []) if isinstance(sg, dict) else []
            for entry in athletes:
                ath = entry.get("athlete", {}) if isinstance(entry, dict) else {}
                if "guler" in normalize_name(ath.get("displayName", "") or ath.get("fullName", "")):
                    raw_stats = entry.get("stats", [])
                    names = sg.get("names", []) or sg.get("labels", [])
                    mapped = dict(zip(names, raw_stats)) if isinstance(raw_stats, list) else {}
                    comp = event.get("competitions", [{}])[0]
                    competitors = comp.get("competitors", [])
                    opp = "Unknown Opponent"
                    venue = "H"
                    for c in competitors:
                        team_name = c.get("team", {}).get("displayName", "")
                        if "real madrid" in normalize_name(team_name):
                            venue = "H" if c.get("homeAway") == "home" else "A"
                        elif team_name:
                            opp = team_name
                    date_iso = str(event.get("date", ""))[:10]
                    return {
                        "event_id": str(event.get("id", "")),
                        "date": date_iso,
                        "competition": "La Liga",
                        "opponent": opp,
                        "venue": venue,
                        "minutes": int(mapped["MIN"]) if str(mapped.get("MIN", "")).isdigit() else None,
                        "goals": int(mapped["G"]) if str(mapped.get("G", "")).isdigit() else 0,
                        "assists": int(mapped["A"]) if str(mapped.get("A", "")).isdigit() else 0,
                        "shots": int(mapped["SH"]) if str(mapped.get("SH", "")).isdigit() else None,
                        "sot": int(mapped["ST"]) if str(mapped.get("ST", "")).isdigit() else None,
                        "passes_completed": None,
                        "passes_total": None,
                        "tackles_won": None,
                        "source": "ESPN public match summary",
                    }
    return None


def update_bounded_log(entry: dict[str, Any]) -> None:
    logs: list[dict[str, Any]] = []
    if LOG_PATH.exists():
        try:
            loaded = json.loads(LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                logs = loaded
        except (ValueError, json.JSONDecodeError):
            logs = []
    logs.insert(0, entry)
    atomic_write_json(LOG_PATH, logs[:MAX_LOG_ENTRIES])


def run_pipeline(dry_run: bool = False) -> int:
    started_at = utc_now_iso()
    if not STATS_PATH.exists():
        print(f"ERROR: {STATS_PATH} not found.", file=sys.stderr)
        return 1

    original = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    validate_stats_schema(original)
    working = copy.deepcopy(original)

    prev_status: dict[str, Any] = {}
    if STATUS_PATH.exists():
        try:
            prev_status = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError):
            prev_status = {}

    status: dict[str, Any] = {
        "last_attempted_utc": started_at,
        "last_successful_utc": prev_status.get("last_successful_utc"),
        "overall_health": "degraded",
        "data_freshness": "stale",
        "matches_checked": 0,
        "new_matches_discovered": 0,
        "records_updated": 0,
        "validation_passed": False,
        "sources": {
            "espn_roster": {"status": "skipped", "error": None},
            "espn_schedule": {"status": "skipped", "error": None},
            "football_data_org": {
                "status": "configured" if os.getenv("FOOTBALL_DATA_API_KEY") else "optional_key_not_set",
                "error": None,
            },
        },
        "api_errors": [],
        "validation_errors": [],
        "notes": "Autonomous pipeline checks ESPN public Real Madrid endpoints. Missing advanced metrics (xG, xA, heatmaps) are never fabricated.",
    }

    records_updated = 0
    existing_keys = {match_key(m) for m in working.get("recent_matches", [])}
    any_source_ok = False

    # STAGE 1: FETCH & NORMALIZE — Roster
    roster_payload, roster_err = fetch_json(ESPN_ROSTER_URL)
    if roster_payload is not None:
        any_source_ok = True
        status["sources"]["espn_roster"]["status"] = "ok"
        guler = extract_guler_from_roster(roster_payload)
        if guler:
            jersey = guler.get("jersey")
            if jersey and str(jersey).isdigit():
                jersey_int = int(jersey)
                if working["player"].get("number") != jersey_int:
                    working["player"]["number"] = jersey_int
                    records_updated += 1
    else:
        status["sources"]["espn_roster"]["status"] = "error"
        status["sources"]["espn_roster"]["error"] = roster_err
        status["api_errors"].append(f"espn_roster: {roster_err}")

    # STAGE 2: FETCH & NORMALIZE — Completed Match Detection
    sched_payload, sched_err = fetch_json(ESPN_SCHEDULE_URL)
    if sched_payload is not None:
        any_source_ok = True
        status["sources"]["espn_schedule"]["status"] = "ok"
        completed = extract_completed_events(sched_payload)
        status["matches_checked"] = len(completed)
        # Inspect most recent completed fixtures only (rate-limit friendly)
        recent_completed = sorted(completed, key=lambda e: str(e.get("date", "")), reverse=True)[:MAX_MATCH_SUMMARIES_PER_RUN]
        for ev in recent_completed:
            ev_id = str(ev.get("id", ""))
            ev_date = str(ev.get("date", ""))[:10]
            # Skip if already tracked by ESPN ID or same date + La Liga
            if any(m.get("event_id") == ev_id or (m.get("date") == ev_date and "la liga" in normalize_name(m.get("competition", ""))) for m in working["recent_matches"]):
                continue
            summary_payload, sum_err = fetch_json(ESPN_SUMMARY_URL.format(event_id=ev_id))
            if summary_payload is None:
                status["api_errors"].append(f"espn_summary({ev_id}): {sum_err}")
                continue
            record = extract_guler_participation(summary_payload, ev)
            if record and record.get("minutes") is not None:
                key = match_key(record)
                if key not in existing_keys:
                    working["recent_matches"].insert(0, record)
                    existing_keys.add(key)
                    status["new_matches_discovered"] += 1
                    records_updated += 1
        # Keep chronological order (newest first)
        working["recent_matches"].sort(key=lambda m: str(m.get("date", "")), reverse=True)
    else:
        status["sources"]["espn_schedule"]["status"] = "error"
        status["sources"]["espn_schedule"]["error"] = sched_err
        status["api_errors"].append(f"espn_schedule: {sched_err}")

    # STAGE 3: VALIDATE & RECONCILE
    try:
        recompute_card_estimate(working)
        validate_stats_schema(working)
        status["validation_passed"] = True
    except Exception as exc:
        status["validation_errors"].append(str(exc))
        status["overall_health"] = "validation_failed"
        print(f"ERROR: Validation failed; aborting save ({exc}).", file=sys.stderr)
        if not dry_run:
            atomic_write_json(STATUS_PATH, status)
            update_bounded_log({
                "timestamp": started_at,
                "result": "validation_failed",
                "records_updated": 0,
                "errors": status["validation_errors"],
            })
        return 1

    # STAGE 4: SAVE (only when validated and changed)
    status["records_updated"] = records_updated
    if any_source_ok:
        status["overall_health"] = "healthy" if not status["api_errors"] else "partial"
        status["last_successful_utc"] = started_at
        status["data_freshness"] = "fresh"
    else:
        status["overall_health"] = "offline"
        status["data_freshness"] = "stale"

    if records_updated > 0 and any_source_ok:
        working["last_updated"] = utc_today()
        if not dry_run:
            atomic_write_json(STATS_PATH, working)
        print(f"Updated data/stats.json ({records_updated} change(s)).")
    else:
        print("No new verified stat changes; data/stats.json preserved intact.")

    if not dry_run:
        atomic_write_json(STATUS_PATH, status)
        update_bounded_log({
            "timestamp": started_at,
            "result": status["overall_health"],
            "matches_checked": status["matches_checked"],
            "new_matches_discovered": status["new_matches_discovered"],
            "records_updated": records_updated,
            "api_errors": len(status["api_errors"]),
        })
    return 0


def main() -> int:
    return run_pipeline(dry_run="--dry-run" in sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
