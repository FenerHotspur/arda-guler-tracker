# Recovery Plan

- **Corrupted JSON**: `health_audit.py` exits non-zero on invalid or missing data files, so maintenance never snapshots or commits a broken state. Restore the file from the previous commit (`git checkout HEAD~1 -- <file>`) or from a backup branch.
- **Manifest drift**: `self_heal.py --verify-manifest` treats changes to `data/stats.json`, `data/update_status.json` and `data/update_log.json` as expected (they are rewritten by `update-stats.yml`) but still requires valid JSON. Any other drift fails the check.
- **Rollback drill**: `self_heal.py --simulate-failure` corrupts a sandbox copy of the archive, confirms the audit blocks it, restores it and confirms a healthy result.
- **Backup branches**: `backup/pre-ecosystem-upgrade` points at the state before the autonomous layer was added.
- **Never**: force-push, delete history, or edit secrets/permissions automatically.
