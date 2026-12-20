#!/usr/bin/env python3
"""Autonomous health audit for Arda Güler Tracker (daily / weekly / monthly).

Checks:
- JSON syntax & required schemas across data/*.json
- Internal relative links and local assets referenced by HTML pages
- Optional live HTTP availability check (--check-live)
- Severity classification distinguishing auto-repairable vs external outage vs human review
- Updates HEALTH_STATUS.json and optionally appends to MAINTENANCE_LOG.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SITE_BASE = "https://fenerhotspur.github.io/arda-guler-tracker/"
HTML_PAGES = ["index.html", "heritage.html", "status.html", "control-center.html"]
JSON_FILES = [
    "data/stats.json",
    "data/football_heritage_archive.json",
    "data/update_status.json",
    "data/update_log.json",
]
USER_AGENT = "arda-guler-tracker-health-audit/1.0 (+https://github.com/FenerHotspur/arda-guler-tracker)"


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def add_issue(issues: list[dict[str, str]], severity: str, category: str, target: str, message: str) -> None:
    issues.append({
        "severity": severity,
        "category": category,
        "target": target,
        "message": message,
    })


def check_json_files(root: Path, issues: list[dict[str, str]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"files_checked": 0, "files_valid": 0, "stats_updated": None, "heritage_profiles": 0, "heritage_collections": 0}
    for rel in JSON_FILES:
        p = root / rel
        summary["files_checked"] += 1
        if not p.exists():
            add_issue(issues, "high", "DATA_ISSUE", rel, "Required JSON file is missing.")
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            add_issue(issues, "critical", "DATA_ISSUE", rel, f"Invalid JSON: {exc}")
            continue
        summary["files_valid"] += 1
        if rel == "data/stats.json":
            summary["stats_updated"] = data.get("updated_at") or data.get("last_updated") or "unknown"
        elif rel == "data/football_heritage_archive.json":
            profs = data.get("profiles", [])
            summary["heritage_profiles"] = len(profs)
            summary["heritage_collections"] = len(data.get("collections", []))
            if len(data.get("collections", [])) != 7:
                add_issue(issues, "medium", "DATA_ISSUE", rel, f"Expected 7 collections, found {len(data.get('collections', []))}.")
            for prof in profs:
                if not str(prof.get("source_url", "")).startswith("https://"):
                    add_issue(issues, "medium", "DATA_ISSUE", rel, f"Non-HTTPS source on profile {prof.get('id')}.")
    return summary


def check_html_links(root: Path, issues: list[dict[str, str]]) -> dict[str, Any]:
    link_re = re.compile(r'(?:href|src)=["\'](\./[^"\'#?]+)["\']')
    pages_checked = 0
    refs_checked = 0
    for rel in HTML_PAGES:
        p = root / rel
        if not p.exists():
            continue
        pages_checked += 1
        text = p.read_text(encoding="utf-8", errors="replace")
        for match in sorted(set(link_re.findall(text))):
            refs_checked += 1
            target_path = (p.parent / match).resolve()
            if not target_path.exists():
                add_issue(issues, "high", "AUTO_REPAIRABLE", rel, f"Broken relative reference: {match}")
    return {"pages_checked": pages_checked, "relative_refs_checked": refs_checked}


def check_live_pages(issues: list[dict[str, str]], timeout: int = 10) -> dict[str, Any]:
    results: dict[str, int | str] = {}
    for page in HTML_PAGES:
        url = SITE_BASE + page
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = resp.getcode()
                results[page] = code
                if code >= 400:
                    add_issue(issues, "high", "EXTERNAL_OUTAGE", url, f"HTTP {code} returned by live site.")
        except urllib.error.HTTPError as exc:
            results[page] = exc.code
            add_issue(issues, "high", "EXTERNAL_OUTAGE", url, f"HTTP error {exc.code}.")
        except Exception as exc:
            results[page] = f"error: {type(exc).__name__}"
            add_issue(issues, "medium", "EXTERNAL_OUTAGE", url, f"Network check failed: {exc}")
    return results


def determine_status(issues: list[dict[str, str]]) -> str:
    if any(i["severity"] == "critical" for i in issues):
        return "critical"
    if any(i["severity"] == "high" for i in issues):
        return "degraded"
    if issues:
        return "warning"
    return "healthy"


def append_maintenance_log(root: Path, mode: str, status: str, issues: list[dict[str, str]], json_summary: dict[str, Any]) -> None:
    log_path = root / "MAINTENANCE_LOG.md"
    now = utc_now_iso()
    entry = (
        f"- **{now}** | mode: `{mode}` | status: `{status}` | "
        f"json: `{json_summary['files_valid']}/{json_summary['files_checked']}` | "
        f"profiles: `{json_summary['heritage_profiles']}` | "
        f"issues: `{len(issues)}`\n"
    )
    if not log_path.exists():
        log_path.write_text("# Maintenance Log\n\nChronological record of automated checks and maintenance runs.\n\n", encoding="utf-8")
    existing = log_path.read_text(encoding="utf-8")
    lines = existing.splitlines(keepends=True)
    header = lines[:4]
    body = lines[4:]
    # Keep last 120 entries to prevent unbounded growth
    new_body = [entry] + body[:119]
    log_path.write_text("".join(header) + "".join(new_body), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run health audit on arda-guler-tracker.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root path")
    parser.add_argument("--mode", choices=["daily", "weekly", "monthly"], default="daily")
    parser.add_argument("--check-live", action="store_true", help="Probe live GitHub Pages URLs")
    parser.add_argument("--write-status", action="store_true", help="Write HEALTH_STATUS.json and append MAINTENANCE_LOG.md")
    args = parser.parse_args()

    root = args.root.resolve()
    issues: list[dict[str, str]] = []
    json_summary = check_json_files(root, issues)
    html_summary = check_html_links(root, issues)
    live_summary = check_live_pages(issues) if args.check_live else {"skipped": True}
    status = determine_status(issues)

    report = {
        "schema_version": "1.0",
        "generated_at": utc_now_iso(),
        "mode": args.mode,
        "overall_status": status,
        "site_url": SITE_BASE,
        "data_integrity": json_summary,
        "html_integrity": html_summary,
        "live_checks": live_summary,
        "issue_count": len(issues),
        "issues": issues,
        "last_successful_maintenance": utc_now_iso() if status in ("healthy", "warning") else None,
    }

    if args.write_status:
        (root / "HEALTH_STATUS.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        append_maintenance_log(root, args.mode, status, issues, json_summary)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    # Do not fail workflow on external transient outages alone; fail on critical/data issues
    blocking = [i for i in issues if i["category"] == "DATA_ISSUE" and i["severity"] in ("critical", "high")]
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
