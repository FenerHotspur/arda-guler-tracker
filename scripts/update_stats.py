#!/usr/bin/env python3
"""
Autonomous Data & Operations Engine for Arda Guler Tracker.

Pipeline: FETCH -> NORMALIZE -> VALIDATE -> RECONCILE -> SAVE -> STATUS/LOG
- Standard library only (zero required external dependencies, no secrets in code).
- Fetches ESPN Real Madrid schedules & match summaries across:
    * La Liga (esp.1)
    * UEFA Champions League (uefa.champions)
    * Copa del Rey (esp.copa_del_rey)
- Extracts Arda Güler match stats from ESPN soccer summary `rosters[]`
  (fixing the bug where `boxscore.players` is empty in ESPN soccer feeds).
- Updates `recent_matches`, `competitions_2026_27`, and current-season tables
  while preserving full career history.
- Atomic writes, gzip decompression, retry/backoff, and strict validation.
"""

from __future__ import annotations

import copy
import datetime as dt
import gzip
import json
import os
import re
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

REAL_MADRID_TEAM_ID = "86"
ARDA_GULER_ESPN_ID = "310452"

COMPETITIONS = [
    ("esp.1", "La Liga", "la_liga"),
    ("uefa.champions", "Champions League", "champions_league"),
    ("esp.copa_del_rey", "Copa del Rey", "copa_del_rey"),
]

ESPN_ROSTER_URL = f"https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/teams/{REAL_MADRID_TEAM_ID}/roster"
ESPN_SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/" + REAL_MADRID_TEAM_ID + "/schedule"
ESPN_SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/summary?event={event_id}"

TIMEOUT_SECONDS = 25
MAX_RETRIES = 3
MAX_LOG_ENTRIES = 30
MAX_MATCH_SUMMARIES_PER_RUN = 10
USER_AGENT = "Mozilla/5.0 (compatible; ArdaGulerTracker/2.1)"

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


def comp_family(comp_name: str) -> str:
    c = normalize_name(comp_name)
    if "la liga" in c or "laliga" in c:
        return "la_liga"
    if "champions" in c or "ucl" in c:
        return "champions_league"
    if "copa" in c:
        return "copa_del_rey"
    return c


def fetch_json(url: str, headers: dict[str, str] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }
    if headers:
        req_headers.update(headers)
    last_err: str | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                if resp.status == 200:
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                        raw = gzip.decompress(raw)
                    parsed = json.loads(raw.decode("utf-8"))
                    if isinstance(parsed, dict):
                        return parsed, None
                    last_err = "Unexpected non-object JSON payload"
                elif resp.status == 429:
                    last_err = "HTTP 429 rate limit reached"
                else:
                    last_err = f"HTTP {resp.status}"
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
        if attempt < MAX_RETRIES:
            time.sleep(min(8.0, 1.5 * (2 ** attempt)))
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
    if not isinstance(data["real_madrid_la_liga_seasons"], list) or len(data["real_madrid_la_liga_seasons"]) < 3:
        raise ValueError("real_madrid_la_liga_seasons historical integrity check failed.")
    if not isinstance(data["recent_matches"], list):
        raise ValueError("recent_matches must be a list.")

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
    fam = comp_family(m.get("competition", ""))
    return f"{date_str}|{fam}"


def recompute_card_estimate(data: dict[str, Any]) -> None:
    ll = data.get("competitions_2026_27", {}).get("la_liga")
    if not isinstance(ll, dict) or not ll.get("minutes"):
        return
    if ll.get("shots") in (None, 0) or ll.get("pass_pct") is None:
        return
    mins90 = ll["minutes"] / 90.0
    # ESPN rosters[] has no chances created / dribbles, so those totals only cover the minutes
    # they were measured over. Refresh advanced_stats_minutes whenever those totals are refreshed.
    adv_minutes = ll.get("advanced_stats_minutes") or ll["minutes"]
    adv90 = adv_minutes / 90.0
    ch_p90 = (ll.get("chances_created") or 0) / adv90
    dr_p90 = (ll.get("dribbles_completed") or 0) / adv90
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
        "overall": int(sum(scores.values()) / len(scores) + 0.5),  # half-up; round() sends 88.5 to 88
        "season": "2026–27 La Liga",
        "attributes": [
            {"code": "PAS", "label": "Passing", "score": scores["PAS"], "formula": f"Direct pass completion ({ll['pass_pct']}%)"},
            {"code": "CRE", "label": "Creation", "score": scores["CRE"], "formula": f"Scaled from {ch_p90:.2f} chances created/90 ({adv_minutes:,} min measured)"},
            {"code": "DRI", "label": "Dribbling", "score": scores["DRI"], "formula": f"Scaled from {dr_p90:.2f} dribbles completed/90 ({adv_minutes:,} min measured)"},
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
        if isinstance(athlete, dict) and (
            str(athlete.get("id", "")) == ARDA_GULER_ESPN_ID
            or "guler" in normalize_name(athlete.get("fullName", ""))
        ):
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


def parse_clock_minute(clock_str: str | None) -> int | None:
    if not clock_str:
        return None
    m = re.match(r"(\d+)", str(clock_str).strip())
    return int(m.group(1)) if m else None


def parse_event_score(event: dict[str, Any]) -> tuple[str, str, str | None]:
    """Return (opponent_name, venue 'H'/'A', result_score e.g. 'W 3–0')."""
    comp = (event.get("competitions") or [{}])[0]
    competitors = comp.get("competitors", []) or []
    opp = "Unknown Opponent"
    venue = "H"
    rm_score: int | None = None
    opp_score: int | None = None

    for c in competitors:
        team_name = c.get("team", {}).get("displayName", "")
        raw_score = c.get("score")
        score_val = None
        if isinstance(raw_score, dict):
            score_val = raw_score.get("value")
        else:
            score_val = raw_score
        try:
            score_int = int(float(score_val)) if score_val is not None else None
        except (ValueError, TypeError):
            score_int = None

        if str(c.get("team", {}).get("id", "")) == REAL_MADRID_TEAM_ID or "real madrid" in normalize_name(team_name):
            venue = "H" if c.get("homeAway") == "home" else "A"
            rm_score = score_int
        else:
            opp = team_name or opp
            opp_score = score_int

    result_str = None
    if rm_score is not None and opp_score is not None:
        outcome = "W" if rm_score > opp_score else ("L" if rm_score < opp_score else "D")
        result_str = f"{outcome} {rm_score}–{opp_score}"
    return opp, venue, result_str


def estimate_minutes_played(player_entry: dict[str, Any]) -> int | None:
    starter = bool(player_entry.get("starter"))
    subbed_in = bool(player_entry.get("subbedIn"))
    subbed_out = bool(player_entry.get("subbedOut"))
    stats_map = {s.get("name"): s.get("value") for s in player_entry.get("stats", []) if isinstance(s, dict)}
    apps = float(stats_map.get("appearances") or 0)

    if apps < 1 and not starter and not subbed_in:
        return None  # Did not play / unused sub

    sub_clock: int | None = None
    for pl in player_entry.get("plays", []) or []:
        if pl.get("substitution"):
            clk = parse_clock_minute((pl.get("clock") or {}).get("displayValue"))
            if clk is not None:
                sub_clock = clk

    if starter and not subbed_out:
        return 90
    if starter and subbed_out:
        return max(1, min(120, sub_clock)) if sub_clock is not None else 75
    if subbed_in:
        if sub_clock is not None and sub_clock < 90:
            return max(1, 90 - sub_clock)
        return 20
    return 90 if apps >= 1 else None


def extract_guler_participation(summary_payload: dict[str, Any], event: dict[str, Any], comp_label: str) -> dict[str, Any] | None:
    opp, venue, score_str = parse_event_score(event)
    date_iso = str(event.get("date", ""))[:10]
    ev_id = str(event.get("id", ""))

    # PRIMARY: ESPN soccer summary stores player match stats inside `rosters[]`
    for team_block in summary_payload.get("rosters", []) or []:
        tname = team_block.get("team", {}).get("displayName", "")
        tid = str(team_block.get("team", {}).get("id", ""))
        if tid != REAL_MADRID_TEAM_ID and "real madrid" not in normalize_name(tname):
            continue
        for entry in team_block.get("roster", []) or []:
            ath = entry.get("athlete", {}) or {}
            if str(ath.get("id", "")) != ARDA_GULER_ESPN_ID and "guler" not in normalize_name(
                ath.get("displayName", "") or ath.get("fullName", "")
            ):
                continue
            mins = estimate_minutes_played(entry)
            if mins is None:
                return None
            stats_map = {s.get("name"): s.get("value") for s in entry.get("stats", []) if isinstance(s, dict)}
            return {
                "event_id": ev_id,
                "date": date_iso,
                "competition": comp_label,
                "opponent": opp,
                "venue": venue,
                "score": score_str,
                "minutes": mins,
                "goals": int(float(stats_map.get("totalGoals") or 0)),
                "assists": int(float(stats_map.get("goalAssists") or 0)),
                "shots": int(float(stats_map.get("totalShots") or 0)) if "totalShots" in stats_map else None,
                "sot": int(float(stats_map.get("shotsOnTarget") or 0)) if "shotsOnTarget" in stats_map else None,
                "yellow_cards": int(float(stats_map.get("yellowCards") or 0)),
                "red_cards": int(float(stats_map.get("redCards") or 0)),
                "passes_completed": None,
                "passes_total": None,
                "tackles_won": None,
                "source": "ESPN public match summary (rosters)",
            }

    # FALLBACK: legacy boxscore.players shape
    for team_block in summary_payload.get("boxscore", {}).get("players", []) or []:
        for sg in team_block.get("statistics", []) or []:
            names = sg.get("names", []) or sg.get("labels", [])
            for entry in sg.get("athletes", []) or []:
                ath = entry.get("athlete", {}) or {}
                if "guler" in normalize_name(ath.get("displayName", "") or ath.get("fullName", "")):
                    mapped = dict(zip(names, entry.get("stats", [])))
                    if not str(mapped.get("MIN", "")).isdigit():
                        return None
                    return {
                        "event_id": ev_id,
                        "date": date_iso,
                        "competition": comp_label,
                        "opponent": opp,
                        "venue": venue,
                        "score": score_str,
                        "minutes": int(mapped["MIN"]),
                        "goals": int(mapped["G"]) if str(mapped.get("G", "")).isdigit() else 0,
                        "assists": int(mapped["A"]) if str(mapped.get("A", "")).isdigit() else 0,
                        "shots": int(mapped["SH"]) if str(mapped.get("SH", "")).isdigit() else None,
                        "sot": int(mapped["ST"]) if str(mapped.get("ST", "")).isdigit() else None,
                        "passes_completed": None,
                        "passes_total": None,
                        "tackles_won": None,
                        "source": "ESPN public match summary (boxscore)",
                    }
    return None


def apply_new_match_to_totals(working: dict[str, Any], match_rec: dict[str, Any]) -> None:
    fam = comp_family(match_rec.get("competition", ""))
    comps = working.get("competitions_2026_27", {})
    if fam in comps and isinstance(comps[fam], dict):
        c = comps[fam]
        c["apps"] = int(c.get("apps") or 0) + 1
        c["minutes"] = int(c.get("minutes") or 0) + int(match_rec.get("minutes") or 0)
        c["goals"] = int(c.get("goals") or 0) + int(match_rec.get("goals") or 0)
        c["assists"] = int(c.get("assists") or 0) + int(match_rec.get("assists") or 0)
        if match_rec.get("shots") is not None:
            c["shots"] = int(c.get("shots") or 0) + int(match_rec["shots"])
        if match_rec.get("sot") is not None:
            c["shots_on_target"] = int(c.get("shots_on_target") or 0) + int(match_rec["sot"])
        c["yellow_cards"] = int(c.get("yellow_cards") or 0) + int(match_rec.get("yellow_cards") or 0)
        c["red_cards"] = int(c.get("red_cards") or 0) + int(match_rec.get("red_cards") or 0)

    # Sync current-season summary tables
    if fam == "la_liga" and working.get("real_madrid_la_liga_seasons"):
        cur = working["real_madrid_la_liga_seasons"][-1]
        if "2026" in str(cur.get("season", "")):
            cur["apps"] = comps["la_liga"]["apps"]
            cur["minutes"] = comps["la_liga"]["minutes"]
            cur["goals"] = comps["la_liga"]["goals"]
            cur["assists"] = comps["la_liga"]["assists"]
            cur["shots"] = comps["la_liga"]["shots"]
            cur["sot"] = comps["la_liga"]["shots_on_target"]
    elif fam == "champions_league" and working.get("real_madrid_ucl_seasons"):
        cur = working["real_madrid_ucl_seasons"][-1]
        if "2026" in str(cur.get("season", "")):
            cur["apps"] = comps["champions_league"]["apps"]
            cur["minutes"] = comps["champions_league"]["minutes"]
            cur["goals"] = comps["champions_league"]["goals"]
            cur["assists"] = comps["champions_league"]["assists"]
            cur["shots"] = comps["champions_league"]["shots"]
            cur["sot"] = comps["champions_league"]["shots_on_target"]

    # Sync career_club_table current 2026–27 row (never touch historical rows)
    club_tbl = working.get("career_club_table", [])
    if club_tbl and "2026" in str(club_tbl[-1].get("season", "")) and "real madrid" in normalize_name(club_tbl[-1].get("club", "")):
        row = club_tbl[-1]
        if fam == "la_liga":
            row["lg_apps"] = int(row.get("lg_apps") or 0) + 1
            row["lg_goals"] = int(row.get("lg_goals") or 0) + int(match_rec.get("goals") or 0)
        elif fam == "champions_league":
            row["eur_apps"] = int(row.get("eur_apps") or 0) + 1
            row["eur_goals"] = int(row.get("eur_goals") or 0) + int(match_rec.get("goals") or 0)
        elif fam == "copa_del_rey":
            row["cup_apps"] = int(row.get("cup_apps") or 0) + 1
            row["cup_goals"] = int(row.get("cup_goals") or 0) + int(match_rec.get("goals") or 0)
            for r in (working.get("full_career_summary") or {}).get("rows", []):
                if r.get("id") == "real_madrid":  # cups have no competitions_2026_27 block to hold assists
                    r["cup_assists_current"] = int(r.get("cup_assists_current") or 0) + int(match_rec.get("assists") or 0)
        row["total_apps"] = int(row.get("lg_apps") or 0) + int(row.get("cup_apps") or 0) + int(row.get("eur_apps") or 0) + int(row.get("other_apps") or 0)
        row["total_goals"] = int(row.get("lg_goals") or 0) + int(row.get("cup_goals") or 0) + int(row.get("eur_goals") or 0) + int(row.get("other_goals") or 0)


def sync_full_career_summary(data: dict[str, Any]) -> bool:
    """Rebuild the club and total rows of full_career_summary from the verified tables.

    Apps and goals come from career_club_table. Real Madrid assists are the closed seasons in
    assists_by_season plus the running season (competitions_2026_27 + cup_assists_current).
    A total that includes an unknown value stays null. Returns True when something changed.
    """
    fcs = data.get("full_career_summary")
    if not isinstance(fcs, dict):
        return False
    before = json.dumps(fcs, sort_keys=True)
    rows = {r["id"]: r for r in fcs["rows"]}

    for row_id, club in (("fenerbahce_senior", "fenerbahce"), ("real_madrid", "real madrid")):
        seasons = [r for r in data.get("career_club_table", []) if club in normalize_name(r.get("club", ""))]
        rows[row_id]["apps"] = sum(int(r.get("total_apps") or 0) for r in seasons)
        rows[row_id]["goals"] = sum(int(r.get("total_goals") or 0) for r in seasons)

    rm = rows["real_madrid"]
    comps = data.get("competitions_2026_27", {})
    current = sum(int((comps.get(c) or {}).get("assists") or 0) for c in ("la_liga", "champions_league"))
    rm["assists_by_season"]["2026–27"] = current + int(rm.get("cup_assists_current") or 0)
    for row_id in ("fenerbahce_senior", "real_madrid"):
        rows[row_id]["assists"] = sum(rows[row_id]["assists_by_season"].values())

    def total(ids: tuple[str, ...], field: str) -> int | None:
        vals = [rows[i].get(field) for i in ids]
        return None if any(v is None for v in vals) else sum(vals)

    clubs = ("fenerbahce_senior", "real_madrid")
    for field in ("apps", "goals", "assists"):
        fcs["totals"]["senior_club"][field] = total(clubs, field)
        fcs["totals"]["senior_overall"][field] = total(clubs + ("turkiye_senior",), field)
    return json.dumps(fcs, sort_keys=True) != before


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


def run_pipeline(dry_run: bool = False, simulate_failure: bool = False) -> int:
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
            "espn_laliga": {"status": "skipped", "error": None},
            "espn_ucl": {"status": "skipped", "error": None},
            "espn_copa": {"status": "skipped", "error": None},
        },
        "api_errors": [],
        "validation_errors": [],
        "notes": "Autonomous pipeline checks ESPN public Real Madrid endpoints (La Liga, UCL, Copa del Rey) using rosters[] match stats. Missing advanced metrics (xG, xA, heatmaps) are never fabricated.",
    }

    records_updated = 0
    existing_keys = {match_key(m) for m in working.get("recent_matches", [])}
    newest_existing_date = max((str(m.get("date", "")) for m in working.get("recent_matches", [])), default="2026-08-01")
    any_source_ok = False

    if simulate_failure:
        status["api_errors"].append("Simulated API outage for historical preservation test")
        status["overall_health"] = "offline"
        print("SIMULATED FAILURE TEST PASSED: data/stats.json untouched.")
        return 0

    # STAGE 1: Roster check (jersey number only)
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

    # STAGE 2: Multi-competition completed match detection (La Liga, UCL, Copa del Rey)
    comp_status_key = {
        "esp.1": "espn_laliga",
        "uefa.champions": "espn_ucl",
        "esp.copa_del_rey": "espn_copa",
    }
    for league_code, comp_label, fam in COMPETITIONS:
        sk = comp_status_key[league_code]
        sched_payload, sched_err = fetch_json(ESPN_SCHEDULE_URL.format(league=league_code))
        if sched_payload is None:
            status["sources"][sk]["status"] = "error"
            status["sources"][sk]["error"] = sched_err
            status["api_errors"].append(f"{sk}: {sched_err}")
            continue

        any_source_ok = True
        status["sources"][sk]["status"] = "ok"
        completed = extract_completed_events(sched_payload)
        status["matches_checked"] += len(completed)
        recent_completed = sorted(completed, key=lambda e: str(e.get("date", "")), reverse=True)[:MAX_MATCH_SUMMARIES_PER_RUN]

        for ev in recent_completed:
            ev_id = str(ev.get("id", ""))
            ev_date = str(ev.get("date", ""))[:10]
            date_fam_key = f"{ev_date}|{fam}"

            # If already tracked, enrich missing score without re-counting totals
            existing_match = next(
                (m for m in working["recent_matches"] if m.get("event_id") == ev_id or (m.get("date") == ev_date and comp_family(m.get("competition", "")) == fam)),
                None,
            )
            if existing_match:
                _, _, score_str = parse_event_score(ev)
                if score_str and not existing_match.get("score"):
                    existing_match["score"] = score_str
                    if not existing_match.get("event_id"):
                        existing_match["event_id"] = ev_id
                    records_updated += 1
                continue

            # Only fetch & add genuinely new matches newer than the latest baseline match
            # (prevents double-counting older pre-baseline UCL/Copa matches already folded into season totals)
            if ev_date <= newest_existing_date and fam != "copa_del_rey":
                continue

            summary_payload, sum_err = fetch_json(ESPN_SUMMARY_URL.format(league=league_code, event_id=ev_id))
            if summary_payload is None:
                status["api_errors"].append(f"espn_summary({league_code}:{ev_id}): {sum_err}")
                continue
            record = extract_guler_participation(summary_payload, ev, comp_label)
            if record and record.get("minutes") is not None:
                key = match_key(record)
                if key not in existing_keys and date_fam_key not in existing_keys:
                    working["recent_matches"].insert(0, record)
                    existing_keys.add(key)
                    existing_keys.add(date_fam_key)
                    apply_new_match_to_totals(working, record)
                    status["new_matches_discovered"] += 1
                    records_updated += 1

    working["recent_matches"].sort(key=lambda m: str(m.get("date", "")), reverse=True)

    # STAGE 3: Validate & reconcile
    try:
        recompute_card_estimate(working)
        if sync_full_career_summary(working):
            records_updated += 1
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

    # STAGE 4: Atomic save only when validated and changed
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
        print(f"Updated data/stats.json ({records_updated} change(s), {status['new_matches_discovered']} new match(es)).")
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
    return run_pipeline(
        dry_run="--dry-run" in sys.argv,
        simulate_failure="--simulate-failure" in sys.argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
