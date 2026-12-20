# Autonomous Operations

1. **08:30 UTC** — `update-stats.yml` refreshes Arda's verified stats (existing pipeline, untouched).
2. **09:45 UTC** — `daily-maintenance.yml` validates the football heritage archive, writes the daily digest, runs the health audit with live page probes, refreshes the SHA-256 manifest and commits only changed outputs (`[skip ci]`).
3. **Weekly / monthly** — `weekly-monthly-audit.yml` compiles all scripts, validates the archive, verifies the manifest, runs the corruption/rollback simulation, checks inline JS and workflow YAML, and uploads an audit report artifact. It never commits.
4. **On demand** — `master-orchestrator.yml` (from `control-center.html`) runs any single operation or `all`, including the 8 agents.

Every workflow uses `permissions: contents: read` at the top level, grants `contents: write` only to jobs that commit, and has its own concurrency group. No secrets are required.
