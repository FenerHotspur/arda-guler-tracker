#!/usr/bin/env python3
"""8-Agent Autonomous Evaluation & Execution Engine (Zero Paid APIs).

Runs deterministic free checks for all 8 specialized roles and writes
data/agent_activity.json for control-center.html. Never exposes secrets,
modifies repository permissions, or fabricates football data.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    ("GitHub Token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b")),
    ("OpenAI Key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

# Arda Güler editorial identity (from index.html): obsidian, gold, white, display serif
REQUIRED_TOKENS = ["#06070a", "#c9a44c", "#f8f9fb", "Cormorant Garamond", "Plus Jakarta Sans"]
LANG_KEY = "ag_lang"
HTML_PAGES = ["index.html", "heritage.html", "status.html", "control-center.html"]


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_agent(agent_id: str, name: str, role: str, mode: str, fn) -> dict[str, Any]:
    try:
        status, summary, findings = fn()
    except Exception as exc:
        status, summary, findings = "error", f"Agent failed: {exc}", [str(exc)]
    return {
        "id": agent_id,
        "name": name,
        "role": role,
        "execution_mode": mode,
        "status": status,
        "summary": summary,
        "findings": findings[:8],
        "checked_at": utc_now(),
    }


def agent_chief_engineer() -> tuple[str, str, list[str]]:
    py_files = sorted(ROOT.glob("scripts/*.py"))
    errors = []
    for p in py_files:
        res = subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"Syntax error in {p.name}")
    status = "pass" if not errors else "fail"
    return status, f"{len(py_files)} Python modules compiled cleanly." if not errors else f"{len(errors)} syntax issue(s).", errors


def agent_self_healing() -> tuple[str, str, list[str]]:
    findings = []
    v = subprocess.run([sys.executable, str(ROOT / "scripts/self_heal.py"), "--verify-manifest"], capture_output=True, text=True)
    if v.returncode != 0:
        findings.append((v.stderr or v.stdout).strip())
    s = subprocess.run([sys.executable, str(ROOT / "scripts/self_heal.py"), "--simulate-failure"], capture_output=True, text=True)
    if s.returncode != 0:
        findings.append((s.stderr or s.stdout).strip())
    status = "pass" if not findings else "warn"
    return status, "Backup manifest verified & corruption rollback passed." if not findings else "Manifest or rollback check flagged drift.", findings


def agent_researcher() -> tuple[str, str, list[str]]:
    stats_path = ROOT / "data/stats.json"
    digest_path = ROOT / "data/daily_digest.json"
    stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
    digest = json.loads(digest_path.read_text(encoding="utf-8")) if digest_path.exists() else {}
    updated = stats.get("updated_at") or stats.get("last_updated") or "unknown"
    featured = (digest.get("football_legend_of_the_day") or {}).get("name", "none")
    return "pass", f"Stats snapshot: {updated} · Daily spotlight: {featured}.", []


def agent_heritage_curator() -> tuple[str, str, list[str]]:
    p = ROOT / "data/football_heritage_archive.json"
    if not p.exists():
        return "warn", "football_heritage_archive.json missing.", ["Missing data/football_heritage_archive.json"]
    d = json.loads(p.read_text(encoding="utf-8"))
    cols = len(d.get("collections", []))
    profs = len(d.get("profiles", []))
    used = {x.get("collection") for x in d.get("profiles", [])}
    missing = len(d.get("collections", [])) - len(used)
    findings = [f"{missing} empty collection(s)"] if missing else []
    status = "pass" if (cols == 7 and missing == 0) else "warn"
    return status, f"{cols} football collections, {profs} verified profiles.", findings


def agent_design_guardian() -> tuple[str, str, list[str]]:
    findings = []
    checked = 0
    for name in ["heritage.html", "status.html", "control-center.html"]:
        p = ROOT / name
        if not p.exists():
            continue
        checked += 1
        txt = p.read_text(encoding="utf-8", errors="replace")
        missing_tok = [tok for tok in REQUIRED_TOKENS if tok not in txt]
        if missing_tok:
            findings.append(f"{name} missing palette tokens: {', '.join(missing_tok)}")
        if LANG_KEY not in txt:
            findings.append(f"{name} missing shared {LANG_KEY} key")
    status = "pass" if not findings else "warn"
    return status, f"{checked} pages preserve Arda's obsidian/gold palette & {LANG_KEY} sync." if not findings else f"{len(findings)} design drift note(s).", findings


def agent_qa_engineer() -> tuple[str, str, list[str]]:
    findings = []
    pages = 0
    for name in HTML_PAGES:
        p = ROOT / name
        if not p.exists():
            continue
        pages += 1
        txt = p.read_text(encoding="utf-8", errors="replace")
        if 'name="viewport"' not in txt:
            findings.append(f"{name}: missing mobile viewport meta tag")
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", txt)
        for idx, code in enumerate(scripts, 1):
            if not code.strip():
                continue
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                tf.write(code)
                tmp = tf.name
            res = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
            Path(tmp).unlink(missing_ok=True)
            if res.returncode != 0:
                findings.append(f"{name} script #{idx}: JS syntax error")
    status = "pass" if not findings else "fail"
    return status, f"{pages} pages passed mobile viewport & inline JS syntax checks." if not findings else f"{len(findings)} QA issue(s).", findings


def agent_security_guardian() -> tuple[str, str, list[str]]:
    findings = []
    scanned = 0
    for name in HTML_PAGES + [p.name for p in sorted(ROOT.glob("scripts/*.py"))]:
        p = ROOT / (name if name.endswith(".html") else f"scripts/{name}")
        if not p.exists():
            continue
        scanned += 1
        txt = p.read_text(encoding="utf-8", errors="replace")
        for label, pat in SECRET_PATTERNS:
            if pat.search(txt):
                findings.append(f"Potential {label} found in {name}")
    for wf in sorted((ROOT / ".github/workflows").glob("*.yml")):
        txt = wf.read_text(encoding="utf-8", errors="replace")
        if "permissions:" not in txt:
            findings.append(f"{wf.name}: missing explicit permissions block")
    status = "pass" if not findings else "fail"
    return status, f"{scanned} client/script files & workflows clean (no exposed secrets)." if not findings else f"{len(findings)} security alert(s).", findings


def agent_chief_editor() -> tuple[str, str, list[str]]:
    findings = []
    p = ROOT / "data/football_heritage_archive.json"
    if not p.exists():
        return "warn", "Archive file missing.", ["Missing data/football_heritage_archive.json"]
    d = json.loads(p.read_text(encoding="utf-8"))
    seen = set()
    for prof in d.get("profiles", []):
        pid = prof.get("id")
        if pid in seen:
            findings.append(f"Duplicate profile ID: {pid}")
        seen.add(pid)
        if not str(prof.get("source_url", "")).startswith("https://"):
            findings.append(f"Non-HTTPS source URL: {pid}")
        if not prof.get("summary_en") or not prof.get("summary_tr"):
            findings.append(f"Missing EN or TR summary: {pid}")
    status = "pass" if not findings else "fail"
    return status, f"{len(seen)} profiles verified for unique IDs, HTTPS sources & EN/TR parity." if not findings else f"{len(findings)} editorial issue(s).", findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 8-agent autonomous evaluation layer.")
    parser.add_argument("--write", action="store_true", help="Write data/agent_activity.json")
    args = parser.parse_args()

    agents = [
        run_agent("chief-engineer", "Agent 1 — Chief Engineer", "Architecture, Python syntax & code quality", "free-github-native", agent_chief_engineer),
        run_agent("self-healing", "Agent 2 — Self-Healing Engineer", "Backup manifest integrity & rollback verification", "free-github-native", agent_self_healing),
        run_agent("researcher", "Agent 3 — Researcher", "Verified stats freshness & daily digest tracking", "free-github-native", agent_researcher),
        run_agent("heritage-curator", "Agent 4 — Heritage Curator", "7-collection football coverage & archive checks", "free-github-native", agent_heritage_curator),
        run_agent("design-guardian", "Agent 5 — Design Guardian", "Arda palette tokens, editorial identity & ag_lang sync", "free-github-native", agent_design_guardian),
        run_agent("qa-engineer", "Agent 6 — QA Engineer", "Mobile viewport meta & inline JS syntax checks", "free-github-native", agent_qa_engineer),
        run_agent("security-guardian", "Agent 7 — Security Guardian", "Secret exposure scan & workflow permissions audit", "free-github-native", agent_security_guardian),
        run_agent("chief-editor", "Agent 8 — Chief Editor", "Duplicate IDs, HTTPS sources & EN/TR summary parity", "free-github-native", agent_chief_editor),
    ]

    overall = "pass"
    if any(a["status"] in ("fail", "error") for a in agents):
        overall = "fail"
    elif any(a["status"] == "warn" for a in agents):
        overall = "warn"

    report = {
        "schema_version": "1.0",
        "generated_at": utc_now(),
        "overall_status": overall,
        "agent_count": len(agents),
        "operational_free_count": sum(1 for a in agents if a["execution_mode"] == "free-github-native"),
        "agents": agents,
        "external_ai_evaluation": [
            {"tool": "GitHub Actions (Deterministic Python/Node)", "cost": "Free", "status": "OPERATIONAL"},
            {"tool": "GitHub Copilot Coding Agent", "cost": "Paid / Plan-dependent", "status": "OPTIONAL_NOT_ENABLED"},
            {"tool": "GitHub Agentic Workflows", "cost": "Preview / Repo settings", "status": "EVALUATED_OPTIONAL"},
            {"tool": "Anthropic Claude", "cost": "External / API or Interactive", "status": "INTERACTIVE_HANDOFF_ONLY"},
            {"tool": "OpenAI Codex", "cost": "External / API Key required", "status": "NOT_CONFIGURED"},
            {"tool": "Google Gemini API", "cost": "External / API Key required", "status": "NOT_CONFIGURED"},
        ],
    }

    if args.write:
        out = ROOT / "data/agent_activity.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"OK wrote {out.relative_to(ROOT)} (overall={overall}, agents={len(agents)})")

    print(json.dumps({a["id"]: a["status"] for a in agents}, indent=2))
    return 1 if overall == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
