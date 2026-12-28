# Promoted Team Survival — Europe's Top Leagues

Tracking the fates of every promoted team across Europe's top leagues over the past ~20 years.

## What we're looking at

Each season, three clubs earn promotion to the top flight. Most struggle. Some survive. A few thrive. This project maps out what actually happens to promoted teams across the Premier League, La Liga, Bundesliga, Serie A, and Ligue 1 — and asks whether the patterns have changed over time as financial gaps between leagues and clubs have widened.

## Outcome categories

- **Immediately relegated** — back down after one season (yo-yo clubs)
- **Survived, then relegated** — held on for a year or two before going down
- **Established mid-table** — found a stable foothold in the top flight
- **Overperformed** — reached European competition or better

## Questions we want to answer

- Which league is hardest to survive in after promotion?
- Which leagues produce the most chronic yo-yo clubs?
- Has the survival rate changed over time as financial gaps widen?
- Does finishing 1st vs. 2nd vs. playoff winner in the second division predict survival?

## Dataset & Pipeline

This repository includes a reproducible Python pipeline (`src/promotion_tracker/`) that ingests and normalizes 22 completed seasons of top-flight tables (`2004-05` to `2025-26`, 2,150 rows — with `2004-05`/`2005-06` as baseline and locked `2026-27` rosters verifying `2025-26` relegations) and 20 seasons of second-division tables (`2005-06` to `2024-25`, 2,103 rows) from Wikipedia, cross-verifies all 110 top-flight seasons against `football-data.co.uk` match logs, and outputs verified CSV/JSON datasets in `data/processed/`.

### Quickstart

```bash
uv sync --extra dev
uv run promotion-tracker all   # fetches raw sources (cached in data/raw/), builds & validates datasets
uv run pytest                  # runs parser, tracker, and end-to-end dataset integrity tests
```

### Generated Datasets (`data/processed/`)

- `promoted_spells.csv` / `promoted_spells.json` — All **281 promoted spells** (`2006-07` to `2025-26`), with immediate Year 1 performance, Tier 2 promotion path, full multi-season spell trajectory, outcome classifications, and yo-yo context.
- `league_standings.csv` & `tier2_standings.csv` — Complete normalized standings for all five top flights and second divisions.
- `club_yoyo_summary.csv` — Club-level promotion frequency, immediate relegation rate, bounce-backs, and chronic yo-yo flags.
- `summary_metrics.json` — Pre-aggregated stats by league, 5-season era, season, promotion method (overall & per league), Tier 2 position/PPG quartiles, conditional survival curves, relegation-slot share, slot recycling, and top overperformers.
- `validation_report.json` — Audit report for structural invariants, relegation continuity, and `football-data.co.uk` cross-checks.

See [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) for the full schema and methodology.

