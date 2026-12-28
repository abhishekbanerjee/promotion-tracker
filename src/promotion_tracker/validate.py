"""Comprehensive data integrity and independent cross-source verification suite."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .config import COHORT_START_YEARS, LEAGUES, T1_START_YEARS, T2_START_YEARS, format_season_ascii
from .fetcher import fd_cache_path
from .tracker import NormalizedStanding, PromotedSpell


def _expected_t1_size(league_id: str, start_year: int) -> int:
    if league_id == "bundesliga":
        return 18
    if league_id == "ligue_1" and start_year >= 2023:
        return 18
    return 20


def _compute_fd_table_multiset(csv_path: Path) -> tuple[int, int, Counter[tuple[int, int, int, int, int, int]]]:
    """Compute team-level (P, W, D, L, GF, GA) multiset from a football-data.co.uk match CSV."""
    stats: dict[str, list[int]] = {}  # team -> [P, W, D, L, GF, GA]
    match_count = 0

    raw_bytes = csv_path.read_bytes()
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(text.splitlines())

    for row in reader:
        home = (row.get("HomeTeam") or "").strip()
        away = (row.get("AwayTeam") or "").strip()
        fthg_s = (row.get("FTHG") or "").strip()
        ftag_s = (row.get("FTAG") or "").strip()
        if not home or not away or not fthg_s or not ftag_s:
            continue
        try:
            hg = int(float(fthg_s))
            ag = int(float(ftag_s))
        except ValueError:
            continue

        match_count += 1
        h = stats.setdefault(home, [0, 0, 0, 0, 0, 0])
        a = stats.setdefault(away, [0, 0, 0, 0, 0, 0])
        h[0] += 1
        a[0] += 1
        h[4] += hg
        h[5] += ag
        a[4] += ag
        a[5] += hg
        if hg > ag:
            h[1] += 1
            a[3] += 1
        elif hg < ag:
            a[1] += 1
            h[3] += 1
        else:
            h[2] += 1
            a[2] += 1

    multiset = Counter(tuple(v) for v in stats.values())
    return len(stats), match_count, multiset


def validate_dataset(
    t1_standings: list[NormalizedStanding],
    t2_standings: list[NormalizedStanding],
    spells: list[PromotedSpell],
    extra_t1_rosters: dict[tuple[str, int], set[str]] | None = None,
) -> dict:
    """Run all structural, continuity, and cross-source checks and return an audit report."""
    errors: list[str] = []
    warnings: list[str] = []

    t1_by_ls: dict[tuple[str, int], list[NormalizedStanding]] = {}
    for row in t1_standings:
        t1_by_ls.setdefault((row.league_id, row.start_year), []).append(row)

    t2_by_ls: dict[tuple[str, int], list[NormalizedStanding]] = {}
    for row in t2_standings:
        t2_by_ls.setdefault((row.league_id, row.start_year), []).append(row)

    # 1. Coverage & structural invariants for T1 and T2
    for lg in LEAGUES:
        for y in T1_START_YEARS:
            rows = t1_by_ls.get((lg.league_id, y), [])
            exp_n = _expected_t1_size(lg.league_id, y)
            if len(rows) != exp_n:
                errors.append(f"T1 {lg.league_id} {format_season_ascii(y)}: expected {exp_n} clubs, got {len(rows)}")
            positions = [r.position for r in rows]
            if positions != list(range(1, len(rows) + 1)):
                errors.append(f"T1 {lg.league_id} {format_season_ascii(y)}: non-contiguous positions {positions}")
            club_ids = [r.club_id for r in rows]
            if len(club_ids) != len(set(club_ids)):
                errors.append(f"T1 {lg.league_id} {format_season_ascii(y)}: duplicate club_ids")

            for r in rows:
                if r.won + r.drawn + r.lost != r.played:
                    errors.append(f"T1 {lg.league_id} {r.season} {r.club_name}: W+D+L != Pld")
                if r.goals_for - r.goals_against != r.goal_difference:
                    errors.append(f"T1 {lg.league_id} {r.season} {r.club_name}: GF-GA != GD")
                if r.points != 3 * r.won + r.drawn and not r.points_footnote:
                    warnings.append(
                        f"T1 {lg.league_id} {r.season} {r.club_name}: pts={r.points} != 3W+D={3*r.won+r.drawn} (no footnote)"
                    )

            total_w = sum(r.won for r in rows)
            total_l = sum(r.lost for r in rows)
            total_gf = sum(r.goals_for for r in rows)
            total_ga = sum(r.goals_against for r in rows)
            if total_w != total_l:
                warnings.append(f"T1 {lg.league_id} {format_season_ascii(y)}: total W ({total_w}) != total L ({total_l})")
            if total_gf != total_ga:
                warnings.append(f"T1 {lg.league_id} {format_season_ascii(y)}: total GF ({total_gf}) != total GA ({total_ga})")

        for y in T2_START_YEARS:
            rows = t2_by_ls.get((lg.league_id, y), [])
            if not (16 <= len(rows) <= 26):
                errors.append(f"T2 {lg.league_id} {format_season_ascii(y)}: unexpected club count {len(rows)}")
            positions = [r.position for r in rows]
            if positions != list(range(1, len(rows) + 1)):
                errors.append(f"T2 {lg.league_id} {format_season_ascii(y)}: non-contiguous positions")

    # 2. Wiki relegated flag vs next-season presence audit (including 2025-26 via 2026-27 rosters)
    wiki_releg_diffs: list[dict] = []
    roster_verified_seasons = 0
    extra = extra_t1_rosters or {}
    for lg in LEAGUES:
        for y in T1_START_YEARS:
            has_next = (lg.league_id, y + 1) in t1_by_ls or (lg.league_id, y + 1) in extra
            if not has_next:
                continue
            roster_verified_seasons += 1
            for r in t1_by_ls[(lg.league_id, y)]:
                if r.relegated != r.wiki_relegated:
                    wiki_releg_diffs.append(
                        {
                            "league_id": lg.league_id,
                            "season": r.season,
                            "club_name": r.club_name,
                            "position": r.position,
                            "actual_relegated": r.relegated,
                            "wiki_relegated": r.wiki_relegated,
                            "note": r.qualification_note,
                        }
                    )

    # 3. Promoted spells checks
    missing_t2_joins = [
        {"spell_id": sp.spell_id, "club_name": sp.club_name, "season": sp.promotion_season}
        for sp in spells
        if sp.tier2_position is None
    ]
    if missing_t2_joins:
        warnings.append(f"{len(missing_t2_joins)} promoted spells did not match a Tier 2 row")

    # Verify promoted count per league-season is sensible (2 or 3, or rare 4)
    spells_by_ls: dict[tuple[str, int], list[PromotedSpell]] = {}
    for sp in spells:
        spells_by_ls.setdefault((sp.league_id, sp.promotion_year), []).append(sp)
    unusual_promo_counts: list[dict] = []
    for lg in LEAGUES:
        for y in COHORT_START_YEARS:
            cnt = len(spells_by_ls.get((lg.league_id, y), []))
            if cnt not in (2, 3):
                unusual_promo_counts.append(
                    {"league_id": lg.league_id, "season": format_season_ascii(y), "count": cnt}
                )
            if cnt == 0:
                errors.append(f"No promoted teams found for {lg.league_id} {format_season_ascii(y)}")

    # 4. Cross-source verification against football-data.co.uk (all 110 top-flight seasons)
    fd_checked = 0
    fd_exact_match = 0
    fd_mismatches: list[dict] = []

    for lg in LEAGUES:
        for y in T1_START_YEARS:
            csv_path = fd_cache_path(lg.league_id, y)
            if not csv_path.exists():
                warnings.append(f"Missing football-data CSV for {lg.league_id} {format_season_ascii(y)}")
                continue
            fd_checked += 1
            fd_teams, fd_matches, fd_ms = _compute_fd_table_multiset(csv_path)
            wiki_rows = t1_by_ls[(lg.league_id, y)]
            wiki_ms = Counter(
                (r.played, r.won, r.drawn, r.lost, r.goals_for, r.goals_against)
                for r in wiki_rows
            )
            if fd_ms == wiki_ms:
                fd_exact_match += 1
            else:
                wiki_only = list((wiki_ms - fd_ms).elements())
                fd_only = list((fd_ms - wiki_ms).elements())
                fd_mismatches.append(
                    {
                        "league_id": lg.league_id,
                        "season": format_season_ascii(y),
                        "wiki_teams": len(wiki_rows),
                        "fd_teams": fd_teams,
                        "wiki_total_matches": sum(r.played for r in wiki_rows) // 2,
                        "fd_total_matches": fd_matches,
                        "diff_team_rows": len(wiki_only),
                        "wiki_only_sample": wiki_only[:3],
                        "fd_only_sample": fd_only[:3],
                    }
                )

    return {
        "passed": len(errors) == 0,
        "summary": {
            "t1_standing_rows": len(t1_standings),
            "t2_standing_rows": len(t2_standings),
            "promoted_spells": len(spells),
            "errors_count": len(errors),
            "warnings_count": len(warnings),
            "roster_verified_t1_seasons": roster_verified_seasons,
            "wiki_vs_actual_relegation_diffs_count": len(wiki_releg_diffs),
            "missing_tier2_joins_count": len(missing_t2_joins),
            "football_data_seasons_checked": fd_checked,
            "football_data_exact_match_seasons": fd_exact_match,
            "football_data_mismatch_seasons": len(fd_mismatches),
        },
        "errors": errors,
        "warnings": warnings,
        "wiki_vs_actual_relegation_diffs": wiki_releg_diffs,
        "missing_tier2_joins": missing_t2_joins,
        "unusual_promotion_counts": unusual_promo_counts,
        "football_data_mismatches": fd_mismatches,
    }
