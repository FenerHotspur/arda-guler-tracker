# AI handoff — arda-guler-tracker

Static GitHub Pages dashboard for Arda Güler's (Real Madrid) match statistics, plus a football heritage archive.
Live site: https://fenerhotspur.github.io/arda-guler-tracker/ (from `HEALTH_STATUS.json`).

## Layout
- Pages: `index.html`, `heritage.html`, `status.html`, `control-center.html`; images in `assets/`.
- Data: `data/stats.json`, `data/update_status.json`, `data/update_log.json`, `data/football_heritage_archive.json`, `data/daily_digest.json`, `data/backup_manifest.json`.
- Scripts: `scripts/update_stats.py`, `health_audit.py`, `self_heal.py`, `daily_digest.py`, `generate_charts.py`, `validate_football_heritage.py`, `agents_orchestrator.py`.
- Workflows (`.github/workflows/`): `update-stats.yml`, `daily-maintenance.yml`, `weekly-monthly-audit.yml`, `master-orchestrator.yml` (manual, from `control-center.html`). Schedules: `AUTONOMOUS_OPERATIONS.md`.

## Rules for agents
- Bots commit data every day: always `git pull` before committing and never overwrite newer bot commits.
- Never type statistics in by hand; data comes only from the ESPN-based update scripts (see `DATA_SOURCES.md`). Missing advanced metrics are left empty, never invented.
- Health: `HEALTH_STATUS.json` (`overall_status`) and `data/update_status.json` (`last_successful_utc`, `api_errors`, `validation_errors`).
- More detail: `SYSTEM_ARCHITECTURE.md`, `RECOVERY_PLAN.md`, `AGENT_MATRIX.md`, `MAINTENANCE_LOG.md`, `CHANGELOG.md`.
