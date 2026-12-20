# System Architecture — Arda Güler Tracker

Static GitHub Pages site plus free, GitHub-native automation. No backend, no paid APIs, no client-side secrets.

## Pages
| Page | Purpose |
|---|---|
| `index.html` | Main Arda Güler dashboard (original design, charts and data — unchanged apart from added nav links). |
| `heritage.html` | Football Heritage Archive: 7 collections, verified profiles, EN/TR. |
| `status.html` | Read-only system health and daily football legend spotlight, EN/TR. |
| `control-center.html` | Zero-token Master Control Center linking to GitHub's `workflow_dispatch` UI, EN/TR. |

The three new pages share the `ag_lang` localStorage key, so EN/TR follows you between them. They reuse Arda's palette (`#06070a`, `#c9a44c`, `#f8f9fb`) and fonts (Cormorant Garamond + Plus Jakarta Sans) from `index.html`.

## Data
| File | Written by |
|---|---|
| `data/stats.json`, `data/update_status.json`, `data/update_log.json` | `update-stats.yml` (existing updater) |
| `data/football_heritage_archive.json` | Curated by hand; validated by `scripts/validate_football_heritage.py` |
| `data/daily_digest.json` | `scripts/daily_digest.py` |
| `data/backup_manifest.json` | `scripts/self_heal.py --snapshot` |
| `data/agent_activity.json` | `scripts/agents_orchestrator.py --write` |
| `HEALTH_STATUS.json`, `MAINTENANCE_LOG.md` | `scripts/health_audit.py --write-status` |

## Workflows
| Workflow | Schedule (UTC) | Writes |
|---|---|---|
| `update-stats.yml` (existing) | 08:30 daily + 23:15 match nights | stats data |
| `daily-maintenance.yml` | 09:45 daily | digest, health, manifest |
| `weekly-monthly-audit.yml` | Mon 07:20, 1st 07:50 | artifact only (read-only) |
| `master-orchestrator.yml` | manual | digest, health, manifest, agent activity |
