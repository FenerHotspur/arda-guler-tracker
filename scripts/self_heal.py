#!/usr/bin/env python3
"""Safe deterministic self-healing, backup manifest, and failure simulation.

Never modifies authentication, secrets, permissions, or fabricates football data.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRITICAL_FILES = [
    "data/stats.json",
    "data/football_heritage_archive.json",
    "data/update_status.json",
    "data/update_log.json",
]
# Files legitimately rewritten by update-stats.yml between snapshots:
# drift on these is reported as expected, never as corruption.
UPDATER_OWNED = {"data/stats.json", "data/update_status.json", "data/update_log.json"}
MANIFEST_PATH = "data/backup_manifest.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_snapshot(root: Path) -> dict:
    entries = {}
    for rel in CRITICAL_FILES:
        p = root / rel
        if p.exists():
            # Verify valid JSON before snapshotting
            json.loads(p.read_text(encoding="utf-8"))
            entries[rel] = {
                "sha256": sha256_file(p),
                "bytes": p.stat().st_size,
            }
    manifest = {
        "schema_version": "1.0",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "files": entries,
    }
    out = root / MANIFEST_PATH
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"OK snapshot written: {MANIFEST_PATH} ({len(entries)} files)")
    return manifest


def verify_manifest(root: Path) -> int:
    mp = root / MANIFEST_PATH
    if not mp.exists():
        print(f"ERROR: missing {MANIFEST_PATH}", file=sys.stderr)
        return 1
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    mismatches = []
    for rel, meta in manifest.get("files", {}).items():
        p = root / rel
        if not p.exists():
            mismatches.append((rel, "missing"))
            continue
        actual = sha256_file(p)
        if actual != meta["sha256"]:
            mismatches.append((rel, f"hash mismatch ({actual[:12]} != {meta['sha256'][:12]})"))
    expected = [m for m in mismatches if m[0] in UPDATER_OWNED and m[1] != "missing"]
    hard = [m for m in mismatches if m not in expected]
    for rel, why in expected:
        # Still must be valid JSON even when legitimately updated
        json.loads((root / rel).read_text(encoding="utf-8"))
        print(f"INFO expected drift (updated by update-stats.yml, valid JSON): {rel}")
    if hard:
        print(f"DRIFT detected in {len(hard)} file(s): {hard}", file=sys.stderr)
        return 2
    print(f"OK manifest verified: {len(manifest.get('files', {}))} files match recorded SHA-256")
    return 0


def simulate_failure(root: Path) -> int:
    """Copy data files to a temp sandbox, corrupt one JSON, and prove health_audit catches & blocks it."""
    with tempfile.TemporaryDirectory() as tmp:
        troot = Path(tmp)
        (troot / "data").mkdir(parents=True, exist_ok=True)
        for rel in CRITICAL_FILES:
            src = root / rel
            if src.exists():
                shutil.copy2(src, troot / rel)
        # Backup copy
        orig_bytes = (troot / "data/football_heritage_archive.json").read_bytes()
        # Inject corruption
        (troot / "data/football_heritage_archive.json").write_text("{corrupt json", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(root / "scripts/health_audit.py"), "--root", str(troot)],
            capture_output=True,
            text=True,
        )
        assert proc.returncode != 0, "Expected health_audit.py to fail on corrupted JSON!"
        # Deterministic rollback from clean backup
        (troot / "data/football_heritage_archive.json").write_bytes(orig_bytes)
        proc2 = subprocess.run(
            [sys.executable, str(root / "scripts/health_audit.py"), "--root", str(troot)],
            capture_output=True,
            text=True,
        )
        assert proc2.returncode == 0, f"Expected health_audit.py to pass after rollback: {proc2.stderr}"
    print("OK failure simulation passed: corruption blocked (exit != 0) and rollback restored healthy state (exit == 0).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe backup manifest & failure simulation utility.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--snapshot", action="store_true")
    parser.add_argument("--verify-manifest", action="store_true")
    parser.add_argument("--simulate-failure", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()

    if args.snapshot:
        create_snapshot(root)
        return 0
    if args.verify_manifest:
        return verify_manifest(root)
    if args.simulate_failure:
        return simulate_failure(root)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
