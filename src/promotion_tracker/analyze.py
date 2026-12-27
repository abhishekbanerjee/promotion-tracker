"""Summary analytics answering all research questions (by league, era, season, and promotion path)."""

from __future__ import annotations

from collections import Counter
from statistics import mean, median

from .config import COHORT_START_YEARS, LAST_COHORT_YEAR, LEAGUES, era_label, format_season_ascii
from .tracker import NormalizedStanding, PromotedSpell


ERAS = ("2006-2010", "2011-2015", "2016-2020", "2021-2025")
FULL_5YR_OBSERVED_MAX_YEAR = LAST_COHORT_YEAR - 4  # 2021-22 through 2025-26 = 5 full seasons observed


def _summarize_group(spells: list[PromotedSpell]) -> dict:
    n = len(spells)
    if n == 0:
        return {"count": 0}

    imm_releg = sum(1 for s in spells if s.y1_relegated)
    survived_y1 = n - imm_releg
    y1_europe = sum(1 for s in spells if s.y1_qualified_europe)
    ever_europe = sum(1 for s in spells if s.ever_qualified_europe_in_spell)
    bounce_obs = [s for s in spells if s.is_immediate_bounce_back is not None]
    bounce_backs = sum(1 for s in bounce_obs if s.is_immediate_bounce_back)
    repeat_promos = sum(1 for s in spells if s.prior_promotions_in_window > 0)

    # Gate Y2/Y3 denominators by full-cohort observability to avoid right-censoring bias
    # (recent cohorts where Y1 failures are known False while Y1 survivors are None).
    y2_obs = [s for s in spells if s.promotion_year <= LAST_COHORT_YEAR - 1]
    y3_obs = [s for s in spells if s.promotion_year <= LAST_COHORT_YEAR - 2]

    pts_above = [
        s.y1_points_above_relegation
        for s in spells
        if s.y1_points_above_relegation is not None
    ]
    ppg_above = [
        s.y1_ppg_above_relegation
        for s in spells
        if s.y1_ppg_above_relegation is not None
    ]
    outcomes = Counter(s.outcome_category for s in spells)
    outcomes_5yr = Counter(s.outcome_5yr_window for s in spells)
    y1_bands = Counter(s.y1_finish_band for s in spells)

    return {
        "count": n,
        "y1_survived_count": survived_y1,
        "y1_relegated_count": imm_releg,
        "y1_survival_rate": round(survived_y1 / n, 4),
        "y1_relegation_rate": round(imm_releg / n, 4),
        "y2_survival_rate": (
            round(sum(1 for s in y2_obs if s.survived_y2) / len(y2_obs), 4)
            if y2_obs
            else None
        ),
        "y3_survival_rate": (
            round(sum(1 for s in y3_obs if s.survived_y3) / len(y3_obs), 4)
            if y3_obs
            else None
        ),
        "avg_y1_position": round(mean(s.y1_position for s in spells), 2),
        "median_y1_position": round(median(s.y1_position for s in spells), 2),
        "avg_y1_position_pct": round(mean(s.y1_position_pct for s in spells), 4),
        "avg_y1_ppg": round(mean(s.y1_ppg for s in spells), 3),
        "avg_y1_points_above_relegation": round(mean(pts_above), 2) if pts_above else None,
        "avg_y1_ppg_above_relegation": round(mean(ppg_above), 3) if ppg_above else None,
        "y1_europe_count": y1_europe,
        "y1_europe_rate": round(y1_europe / n, 4),
        "ever_europe_count": ever_europe,
        "ever_europe_rate": round(ever_europe / n, 4),
        "immediate_bounce_back_count": bounce_backs,
        "immediate_bounce_back_observable_count": len(bounce_obs),
        "immediate_bounce_back_rate": (
            round(bounce_backs / len(bounce_obs), 4) if bounce_obs else None
        ),
        "repeat_promotion_rate": round(repeat_promos / n, 4),
        "avg_spell_length_seasons": round(mean(s.spell_length_seasons for s in spells), 2),
        "y1_finish_bands": dict(y1_bands),
        "outcome_categories": dict(outcomes),
        "outcome_5yr_window": dict(outcomes_5yr),
    }


def _compute_survival_curve(spells: list[PromotedSpell]) -> dict:
    """Compute conditional attrition (Y1, Y2|Y1, Y3|Y2) and unbiased 5-year survival."""
    n = len(spells)
    y1_releg = sum(1 for s in spells if s.y1_relegated)

    y2_elig = [s for s in spells if s.survived_y1 and s.survived_y2 is not None]
    y2_releg = sum(1 for s in y2_elig if not s.survived_y2)

    y3_elig = [s for s in y2_elig if s.survived_y2 and s.survived_y3 is not None]
    y3_releg = sum(1 for s in y3_elig if not s.survived_y3)

    y5_elig = [s for s in spells if s.promotion_year <= FULL_5YR_OBSERVED_MAX_YEAR]
    y5_surv = sum(
        1
        for s in y5_elig
        if s.spell_length_seasons >= 5
        and not (s.spell_length_seasons == 5 and s.spell_status == "relegated")
    )

    return {
        "n_spells": n,
        "y1_relegated_count": y1_releg,
        "y1_relegation_rate": round(y1_releg / n, 4) if n else None,
        "y2_eligible_count": len(y2_elig),
        "y2_relegated_count": y2_releg,
        "y2_conditional_relegation_rate": round(y2_releg / len(y2_elig), 4) if y2_elig else None,
        "y3_eligible_count": len(y3_elig),
        "y3_relegated_count": y3_releg,
        "y3_conditional_relegation_rate": round(y3_releg / len(y3_elig), 4) if y3_elig else None,
        "y5_eligible_count": len(y5_elig),
        "y5_survived_count": y5_surv,
        "y5_survival_rate": round(y5_surv / len(y5_elig), 4) if y5_elig else None,
    }


def _compute_relegation_slot_share(
    t1_standings: list[NormalizedStanding],
    spells: list[PromotedSpell],
) -> dict:
    """Measure the share of all top-flight relegation spots filled by newly promoted clubs."""
    tot_all = 0
    tot_by_era: Counter[str] = Counter()
    tot_by_league: Counter[str] = Counter()
    tot_by_league_era: Counter[tuple[str, str]] = Counter()

    for row in t1_standings:
        if row.start_year < 2006 or not row.relegated:
            continue
        er = era_label(row.start_year)
        tot_all += 1
        tot_by_era[er] += 1
        tot_by_league[row.league_id] += 1
        tot_by_league_era[(row.league_id, er)] += 1

    promo_all = sum(1 for s in spells if s.y1_relegated)
    promo_by_era = Counter(s.era for s in spells if s.y1_relegated)
    promo_by_league = Counter(s.league_id for s in spells if s.y1_relegated)
    promo_by_league_era = Counter((s.league_id, s.era) for s in spells if s.y1_relegated)

    def _ratio(num: int, den: int) -> dict:
        return {
            "promoted_relegated": num,
            "total_relegated": den,
            "share": round(num / den, 4) if den else None,
        }

    return {
        "overall": _ratio(promo_all, tot_all),
        "by_era": {era: _ratio(promo_by_era[era], tot_by_era[era]) for era in ERAS},
        "by_league": {
            lg.league_id: _ratio(promo_by_league[lg.league_id], tot_by_league[lg.league_id])
            for lg in LEAGUES
        },
        "by_league_and_era": {
            lg.league_id: {
                era: _ratio(
                    promo_by_league_era[(lg.league_id, era)],
                    tot_by_league_era[(lg.league_id, era)],
                )
                for era in ERAS
            }
            for lg in LEAGUES
        },
    }


def _compute_tier2_ppg_quartiles(spells: list[PromotedSpell]) -> list[dict]:
    with_ppg = sorted(
        [s for s in spells if s.tier2_ppg is not None],
        key=lambda s: (s.tier2_ppg, s.spell_id),
    )
    if len(with_ppg) < 4:
        return []
    q = len(with_ppg) // 4
    labels = ("Q1_bottom_25pct", "Q2_25_to_50pct", "Q3_50_to_75pct", "Q4_top_25pct")
    result: list[dict] = []
    for idx, label in enumerate(labels):
        sl = with_ppg[idx * q : (idx + 1) * q if idx < 3 else len(with_ppg)]
        entry = _summarize_group(sl)
        entry["quartile"] = label
        entry["tier2_ppg_min"] = sl[0].tier2_ppg
        entry["tier2_ppg_max"] = sl[-1].tier2_ppg
        result.append(entry)
    return result


def compute_summary_metrics(
    spells: list[PromotedSpell],
    club_yoyo: list[dict],
    t1_standings: list[NormalizedStanding] | None = None,
) -> dict:
    """Compute structured summary metrics across leagues, eras, seasons, and promotion paths."""
    by_league = {}
    slot_recycling_by_league = {}
    for lg in LEAGUES:
        lg_spells = [s for s in spells if s.league_id == lg.league_id]
        lg_clubs = [c for c in club_yoyo if c["league_id"] == lg.league_id]
        chronic = [c for c in lg_clubs if c["is_chronic_yoyo"]]
        multi_promo_slots = sum(
            c["promotions_count"] for c in lg_clubs if c["promotions_count"] >= 2
        )
        recycling_rate = round(multi_promo_slots / len(lg_spells), 4) if lg_spells else 0.0

        entry = _summarize_group(lg_spells)
        entry["league_name"] = lg.name
        entry["country"] = lg.country
        entry["unique_promoted_clubs"] = len(lg_clubs)
        entry["recycled_slots_count"] = multi_promo_slots
        entry["slot_recycling_rate"] = recycling_rate
        entry["chronic_yoyo_clubs_count"] = len(chronic)
        entry["chronic_yoyo_clubs"] = [c["club_name"] for c in chronic]
        by_league[lg.league_id] = entry

        slot_recycling_by_league[lg.league_id] = {
            "league_name": lg.name,
            "total_promotion_slots": len(lg_spells),
            "unique_promoted_clubs": len(lg_clubs),
            "recycled_slots_count": multi_promo_slots,
            "slot_recycling_rate": recycling_rate,
            "chronic_yoyo_clubs_count": len(chronic),
            "chronic_yoyo_clubs": [
                {"club_name": c["club_name"], "promotions_count": c["promotions_count"]}
                for c in chronic
            ],
        }

    by_era = {era: _summarize_group([s for s in spells if s.era == era]) for era in ERAS}

    by_league_and_era: dict[str, dict[str, dict]] = {}
    for lg in LEAGUES:
        by_league_and_era[lg.league_id] = {
            era: _summarize_group(
                [s for s in spells if s.league_id == lg.league_id and s.era == era]
            )
            for era in ERAS
        }

    # Fixed 5-year window outcomes for unbiased cross-era comparison (2006-2020 full eras)
    outcome_5yr_window_by_era = {}
    for era in ERAS[:3]:
        era_spells = [
            s for s in spells if s.era == era and s.promotion_year <= FULL_5YR_OBSERVED_MAX_YEAR
        ]
        n = len(era_spells)
        cnt = Counter(s.outcome_5yr_window for s in era_spells)
        outcome_5yr_window_by_era[era] = {
            "count": n,
            "counts": dict(cnt),
            "rates": {k: round(v / n, 4) for k, v in cnt.items()} if n else {},
        }

    survival_curves = {
        "overall": _compute_survival_curve(spells),
        "by_league": {
            lg.league_id: _compute_survival_curve(
                [s for s in spells if s.league_id == lg.league_id]
            )
            for lg in LEAGUES
        },
    }

    by_season = []
    all_relegated_sweeps = []
    for y in COHORT_START_YEARS:
        season_str = format_season_ascii(y)
        s_spells = [s for s in spells if s.promotion_year == y]
        row = _summarize_group(s_spells)
        row["season"] = season_str
        row["start_year"] = y
        by_season.append(row)

        for lg in LEAGUES:
            ls_spells = [s for s in s_spells if s.league_id == lg.league_id]
            if ls_spells and all(s.y1_relegated for s in ls_spells):
                all_relegated_sweeps.append(
                    {
                        "league_id": lg.league_id,
                        "league_name": lg.name,
                        "season": season_str,
                        "clubs": [s.club_name for s in ls_spells],
                    }
                )

    methods = ("champion", "automatic", "playoff_winner", "administrative")
    by_promotion_method = {
        m: _summarize_group([s for s in spells if s.promotion_method == m])
        for m in methods
        if any(s.promotion_method == m for s in spells)
    }

    by_league_and_promotion_method: dict[str, dict[str, dict]] = {}
    for lg in LEAGUES:
        by_league_and_promotion_method[lg.league_id] = {
            m: _summarize_group(
                [s for s in spells if s.league_id == lg.league_id and s.promotion_method == m]
            )
            for m in methods
            if any(s.league_id == lg.league_id and s.promotion_method == m for s in spells)
        }

    by_tier2_position = {}
    for label, pred in [
        ("1st", lambda s: s.tier2_position == 1),
        ("2nd", lambda s: s.tier2_position == 2),
        ("3rd", lambda s: s.tier2_position == 3),
        ("4th_or_lower", lambda s: s.tier2_position is not None and s.tier2_position >= 4),
    ]:
        by_tier2_position[label] = _summarize_group([s for s in spells if pred(s)])

    y1_europe_achievers = [
        {
            "league_name": s.league_name,
            "season": s.promotion_season,
            "club_name": s.club_name,
            "y1_position": s.y1_position,
            "y1_points": s.y1_points,
            "competition": s.y1_europe_competition,
            "promotion_method": s.promotion_method,
        }
        for s in sorted(
            [sp for sp in spells if sp.y1_qualified_europe],
            key=lambda x: (x.y1_position, -x.promotion_year),
        )
    ]

    top_overperformers = [
        {
            "spell_id": s.spell_id,
            "league_id": s.league_id,
            "league_name": s.league_name,
            "club_name": s.club_name,
            "promotion_season": s.promotion_season,
            "promotion_method": s.promotion_method,
            "y1_position": s.y1_position,
            "best_position_in_spell": s.best_position_in_spell,
            "best_position_season": s.best_position_season,
            "best_europe_competition": s.best_europe_competition,
            "spell_length_seasons": s.spell_length_seasons,
            "spell_status": s.spell_status,
        }
        for s in sorted(
            [
                sp
                for sp in spells
                if sp.ever_qualified_europe_in_spell and sp.best_position_in_spell <= 4
            ],
            key=lambda x: (x.best_position_in_spell, x.promotion_year, x.league_id),
        )
    ]

    relegation_slot_share = (
        _compute_relegation_slot_share(t1_standings, spells) if t1_standings else None
    )

    return {
        "dataset_window": "2006-07 to 2025-26 (20 completed seasons, top-flight baseline 2004-05 to 2005-06)",
        "overall": _summarize_group(spells),
        "by_league": by_league,
        "by_era": by_era,
        "by_league_and_era": by_league_and_era,
        "outcome_5yr_window_by_era": outcome_5yr_window_by_era,
        "survival_curves": survival_curves,
        "relegation_slot_share": relegation_slot_share,
        "slot_recycling_by_league": slot_recycling_by_league,
        "by_season": by_season,
        "by_promotion_method": by_promotion_method,
        "by_league_and_promotion_method": by_league_and_promotion_method,
        "by_tier2_position": by_tier2_position,
        "by_tier2_ppg_quartile": _compute_tier2_ppg_quartiles(spells),
        "all_relegated_sweeps": all_relegated_sweeps,
        "y1_europe_achievers": y1_europe_achievers,
        "top_overperformers": top_overperformers,
        "top_yoyo_clubs": club_yoyo[:25],
    }
