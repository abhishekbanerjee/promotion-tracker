# Data Dictionary & Methodology

All processed datasets live in `data/processed/` and are generated reproducibly by `uv run promotion-tracker all` (or `uv run promotion-tracker build` from cached raw files).

## Coverage & Sources

- **Top-flight leagues (Tier 1):** Premier League (England), La Liga (Spain), Bundesliga (Germany), Serie A (Italy), Ligue 1 (France) — **22 completed seasons (`2004-05` to `2025-26`)**, 2,150 club-season rows. `2004-05` and `2005-06` serve as the two-year baseline so both `2006-07` promotions and `2006-07` immediate bounce-backs are fully observed across all 20 cohorts, and the locked **ongoing `2026-27` rosters** are fetched strictly to verify `2025-26` relegations by next-season presence (all 110/110 seasons roster-verified, never exporting unfinished `2026-27` standings).
- **Second divisions (Tier 2):** Championship, Segunda División, 2. Bundesliga, Serie B, Ligue 2 — **20 seasons (`2005-06` to `2024-25`)**, 2,103 club-season rows, joined to every promoted club entering `2006-07` through `2025-26`.
- **Primary source:** Wikipedia rendered season tables (`Module:Sports table`), which capture official final standings including points deductions, head-to-head tiebreakers, play-off outcomes, and European qualification notes. Canonical club IDs are resolved via MediaWiki's redirect API.
- **Independent cross-verification:** All 110 top-flight seasons are cross-checked against match-level CSVs from `football-data.co.uk` (`E0`, `SP1`, `D1`, `I1`, `F1`).

---

## Output Files (`data/processed/`)

### 1. `promoted_spells.csv` & `promoted_spells.json`
Core dataset: **281 promoted team-spells** (`2006-07` through `2025-26`). `promoted_spells.json` contains identical top-level fields plus a nested `seasons` array with every year-by-year finish during the spell.

| Column | Type | Description |
| --- | --- | --- |
| `spell_id` | string | Unique identifier (`{league_id}__{promotion_season}__{club_id}`) |
| `league_id` | string | `premier_league`, `la_liga`, `bundesliga`, `serie_a`, `ligue_1` |
| `league_name`, `country` | string | Human-readable league name and country |
| `promotion_season` | string | First top-flight season after promotion (`2006-07` .. `2025-26`) |
| `promotion_year` | int | Start year of `promotion_season` (`2006` .. `2025`) |
| `era` | string | 5-season block (`2006-2010`, `2011-2015`, `2016-2020`, `2021-2025`) |
| `club_id`, `club_name` | string | Canonical club slug (from resolved Wikipedia page) and clean display name |
| `tier2_season` | string | Preceding second-division season (`2005-06` .. `2024-25`) |
| `tier2_position` | int | Regular-season finishing rank in Tier 2 |
| `tier2_points`, `tier2_played`, `tier2_ppg` | int/float | Tier 2 points, matches played, and points per game |
| `promotion_method` | string | `champion` (1st), `automatic` (2nd/3rd automatic), `playoff_winner`, or `administrative` |
| `league_size` | int | Number of clubs in the top flight during Year 1 (18 or 20) |
| `y1_position` | int | Final top-flight position in Year 1 |
| `y1_position_pct` | float | Normalized rank percentile `(league_size - y1_position) / (league_size - 1)` (`1.0` = 1st, `0.0` = last) |
| `y1_played`, `y1_won`, `y1_drawn`, `y1_lost` | int | Year 1 match record |
| `y1_goals_for`, `y1_goals_against`, `y1_goal_difference` | int | Year 1 goal totals |
| `y1_points`, `y1_ppg` | int/float | Year 1 official points and points per game |
| `y1_relegated` | bool | Whether the club was immediately relegated after Year 1 |
| `y1_qualified_europe` | bool | Whether the club qualified for a major UEFA competition (`UCL`, `UEL`, `UECL`, `UEFA_CUP`) in Year 1 |
| `y1_europe_competition` | string | `UCL`, `UEL`, `UECL`, `UEFA_CUP`, `INTERTOTO`, or `NONE` |
| `y1_points_above_relegation` | int | Year 1 points minus the highest points total among on-pitch relegated clubs in that league-season |
| `y1_ppg_above_relegation` | float | Year 1 PPG minus the highest PPG among on-pitch relegated clubs (normalizes across 34-game, 38-game, and COVID-curtailed seasons) |
| `y1_finish_band` | string | `europe`, `top_half`, `lower_mid`, or `relegated` |
| `spell_length_seasons` | int | Consecutive top-flight seasons in this spell (1+) |
| `spell_status` | string | `relegated` or `active` (still in top flight after `2025-26`) |
| `relegated_season` | string/null | Season in which the spell ended in relegation (`null` if `active`) |
| `best_position_in_spell`, `best_position_season` | int/string | Highest league finish achieved during the spell and the season achieved |
| `ever_qualified_europe_in_spell` | bool | Qualified for a major UEFA competition at any point during the spell |
| `first_europe_season`, `best_europe_competition` | string/null | First season of European qualification and highest major UEFA tier reached (`NONE` if never qualified) |
| `ever_qualified_europe_within_3y`, `_within_5y` | bool | Qualified for Europe within the first 3 or 5 seasons of the spell |
| `survived_y1`, `survived_y2`, `survived_y3` | bool/null | Survival milestones (`null` when right-censored by `2025-26`) |
| `outcome_category` | string | Full-spell category: `immediately_relegated` (1 yr), `overperformed` (reached Europe), `survived_then_relegated` (2–3 yrs before drop), `established_mid_table` (4+ yrs without Europe), or `in_progress` (active <4 yrs, no Europe yet) |
| `outcome_5yr_window` | string | Fixed 5-season horizon outcome for unbiased cross-era comparisons (`right_censored` for active spells <5 yrs) |
| `prior_promotions_in_window` | int | Number of earlier promotions for this club within `2006-07..2025-26` |
| `seasons_since_last_top_flight` | int/null | Seasons spent outside the top flight since the club's last top-flight season in the dataset (`1` = immediate bounce-back) |
| `is_immediate_bounce_back` | bool/null | `true` when `seasons_since_last_top_flight == 1` (observed for all 20 cohorts thanks to the `2004-05` baseline; `null` only if `y - 2 < BASELINE_START_YEAR`) |

### 2. `league_standings.csv` & `tier2_standings.csv`
Complete normalized league tables for all 110 top-flight seasons (`2004-05`–`2025-26`) and 100 Tier 2 seasons (`2005-06`–`2024-25`).

### 3. `club_yoyo_summary.csv`
Club-level aggregation of promotions, immediate relegations, immediate bounce-backs, average Year 1 position, and chronic yo-yo status (`promotions_count >= 3` and `total_relegations_from_spells >= 2`).

### 4. `summary_metrics.json` & `validation_report.json`
Pre-aggregated metrics ready for dashboards and reporting:
- `overall`, `by_league`, `by_era`, `by_league_and_era`, `by_season` — Year 1 survival/relegation, average position & normalized percentile, PPG, points cushion above relegation, and full-spell / 5-year outcomes.
- `survival_curves` — Conditional attrition curves (`Y1`, `Y2 | survived Y1`, `Y3 | survived Y2`) and unbiased 5-year survival (`2006-07`–`2021-22` cohorts) overall and per league.
- `relegation_slot_share` — Share of all top-flight relegation spots filled by newly promoted clubs across eras and leagues.
- `slot_recycling_by_league` — Unique clubs vs. total promotion slots, share of slots going to repeat-promoted clubs (`2+` promotions), and chronic yo-yo club lists.
- `by_promotion_method`, `by_league_and_promotion_method`, `by_tier2_position`, `by_tier2_ppg_quartile` — Survival and European-qualification breakdowns by promotion route and Tier 2 dominance.
- `outcome_5yr_window_by_era`, `all_relegated_sweeps`, `y1_europe_achievers`, `top_overperformers`, `top_yoyo_clubs` — Unbiased cross-era comparisons and notable club lists.
- `validation_report.json` — Full machine-readable audit of structural invariants, relegation continuity, and `football-data.co.uk` cross-checks.
