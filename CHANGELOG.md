# Changelog

## 2026-12-21 — Full Career Totals
- Added `full_career_summary` to `data/stats.json` (academy, senior club, Türkiye by competition, separate totals) with a source for every row; unverified values are `null` and render as `—`.
- Added the Full Career Totals section to `index.html`; the Career menu link opens it. `FALLBACK` synced with `data/stats.json`.
- Added assists for Türkiye by competition, per club season, and in every senior total.
- `update_stats.py` rebuilds the club rows and totals after each new match.

## 2026-12-21 — Autonomous layer
- Added `heritage.html`, `status.html`, `control-center.html` in Arda's existing visual identity, EN/TR with shared `ag_lang`.
- Added `health_audit.py`, `self_heal.py`, `daily_digest.py`, `agents_orchestrator.py`.
- Added `daily-maintenance.yml`, `weekly-monthly-audit.yml`, `master-orchestrator.yml`.
- Added Heritage / Status / Control Center links to the `index.html` navigation (additive only).

## 2026-12-21 — Football Heritage Archive starter
- Added `data/football_heritage_archive.json` (7 collections, 8 verified profiles) and `scripts/validate_football_heritage.py`.
