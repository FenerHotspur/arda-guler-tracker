# Data Sources

- **Arda Güler stats** (`data/stats.json`): maintained by the existing `update-stats.yml` pipeline (ESPN public endpoints and the sources listed inside the file). The autonomous layer only reads this file.
- **Football Heritage Archive** (`data/football_heritage_archive.json`): verified public encyclopedia and official governing-body HTTPS links only. Every profile has a `source_url`, an English and a Turkish summary.
- **Daily digest**: derived deterministically from the two files above (profile chosen by UTC day of year). No live stats are invented.
