"""Unit and regression tests for summary metrics, censoring boundaries, and analytics consistency."""

import json

from promotion_tracker.analyze import _compute_tier2_ppg_quartiles, _summarize_group
from promotion_tracker.config import LAST_COHORT_YEAR, PROCESSED_DATA_DIR
from promotion_tracker.tracker import PromotedSpell


def _mock_spell(
    *,
    promotion_year: int,
    y1_relegated: bool,
    survived_y2: bool | None,
    survived_y3: bool | None,
    is_bounce_back: bool | None = False,
    tier2_ppg: float | None = 1.85,
) -> PromotedSpell:
    return PromotedSpell(
        spell_id=f"premier_league__{promotion_year}__club_{promotion_year}_{int(y1_relegated)}",
        league_id="premier_league",
        league_name="Premier League",
        country="England",
        promotion_season=f"{promotion_year}-{str(promotion_year + 1)[-2:]}",
        promotion_year=promotion_year,
        era="2021-2025",
        club_id=f"club_{promotion_year}_{int(y1_relegated)}",
        club_name="Mock FC",
        tier2_season=f"{promotion_year - 1}-{str(promotion_year)[-2:]}",
        tier2_position=1,
        tier2_points=85,
        tier2_played=46,
        tier2_ppg=tier2_ppg,
        promotion_method="champion",
        league_size=20,
        y1_position=19 if y1_relegated else 14,
        y1_position_pct=0.05 if y1_relegated else 0.32,
        y1_played=38,
        y1_won=6 if y1_relegated else 12,
        y1_drawn=8,
        y1_lost=24 if y1_relegated else 18,
        y1_goals_for=28,
        y1_goals_against=68 if y1_relegated else 48,
        y1_goal_difference=-40 if y1_relegated else -20,
        y1_points=26 if y1_relegated else 44,
        y1_ppg=0.684 if y1_relegated else 1.158,
        y1_relegated=y1_relegated,
        y1_qualified_europe=False,
        y1_europe_competition="NONE",
        y1_points_above_relegation=-9 if y1_relegated else 9,
        y1_ppg_above_relegation=-0.237 if y1_relegated else 0.237,
        y1_finish_band="relegated" if y1_relegated else "lower_mid",
        y1_qualification_note="",
        spell_length_seasons=1,
        spell_status="relegated" if y1_relegated else "active",
        relegated_season=f"{promotion_year}-{str(promotion_year + 1)[-2:]}" if y1_relegated else None,
        best_position_in_spell=19 if y1_relegated else 14,
        best_position_season=f"{promotion_year}-{str(promotion_year + 1)[-2:]}",
        ever_qualified_europe_in_spell=False,
        first_europe_season=None,
        best_europe_competition="NONE",
        ever_qualified_europe_within_3y=False,
        ever_qualified_europe_within_5y=False,
        survived_y1=not y1_relegated,
        survived_y2=survived_y2,
        survived_y3=survived_y3,
        outcome_category="immediately_relegated" if y1_relegated else "in_progress",
        outcome_5yr_window="immediately_relegated" if y1_relegated else "right_censored",
        prior_promotions_in_window=0,
        seasons_since_last_top_flight=None,
        is_immediate_bounce_back=is_bounce_back,
        seasons=[],
    )


def test_summarize_group_unbiased_right_and_left_censoring():
    # Regression test: 2025-26 Y1 failures have survived_y2=False while Y1 survivors have None.
    # _summarize_group must return None for 2025-26 Y2/Y3 rates (not 0.0) and exclude 2025-26
    # failures from cross-season Y2/Y3 denominators.
    s_2025_fail = _mock_spell(
        promotion_year=LAST_COHORT_YEAR,
        y1_relegated=True,
        survived_y2=False,
        survived_y3=False,
        is_bounce_back=True,
    )
    s_2025_surv = _mock_spell(
        promotion_year=LAST_COHORT_YEAR,
        y1_relegated=False,
        survived_y2=None,
        survived_y3=None,
        is_bounce_back=False,
    )
    s_2023_surv = _mock_spell(
        promotion_year=LAST_COHORT_YEAR - 2,
        y1_relegated=False,
        survived_y2=True,
        survived_y3=True,
        is_bounce_back=None,  # simulates left-censored 2006-07 cohort
    )

    # Single censored season (2025-26): Y2 and Y3 must be None, not 0.0
    res_2025 = _summarize_group([s_2025_fail, s_2025_surv])
    assert res_2025["y1_survival_rate"] == 0.5
    assert res_2025["y2_survival_rate"] is None
    assert res_2025["y3_survival_rate"] is None
    assert res_2025["immediate_bounce_back_rate"] == 0.5

    # Mixed cohorts: only s_2023_surv is observable for Y2 and Y3 -> both rates must be 1.0
    res_mixed = _summarize_group([s_2025_fail, s_2025_surv, s_2023_surv])
    assert res_mixed["y2_survival_rate"] == 1.0
    assert res_mixed["y3_survival_rate"] == 1.0
    # Left-censored bounce-back (None) excluded from denominator -> 1 / 2 = 0.5
    assert res_mixed["immediate_bounce_back_observable_count"] == 2
    assert res_mixed["immediate_bounce_back_rate"] == 0.5


def test_tier2_ppg_quartiles_handles_small_inputs():
    spells = [
        _mock_spell(promotion_year=2020, y1_relegated=False, survived_y2=True, survived_y3=True)
        for _ in range(3)
    ]
    assert _compute_tier2_ppg_quartiles(spells) == []


def test_summary_metrics_deep_analytics_consistency():
    summary = json.loads((PROCESSED_DATA_DIR / "summary_metrics.json").read_text(encoding="utf-8"))

    # Recent censored seasons must report None (not 0.0) for unobserved Y2/Y3 horizons
    by_season = {row["season"]: row for row in summary["by_season"]}
    assert by_season["2025-26"]["y2_survival_rate"] is None
    assert by_season["2025-26"]["y3_survival_rate"] is None
    assert by_season["2024-25"]["y3_survival_rate"] is None
    # With 2004-05 baseline included, immediate bounce-back is observed for all 20 cohorts (including 2006-07)
    assert by_season["2006-07"]["immediate_bounce_back_rate"] is not None
    assert summary["overall"]["immediate_bounce_back_observable_count"] == summary["overall"]["count"]

    # Survival curves: check numerators <= denominators
    for scope, curve in [
        ("overall", summary["survival_curves"]["overall"]),
        *summary["survival_curves"]["by_league"].items(),
    ]:
        assert curve["y1_relegated_count"] <= curve["n_spells"], scope
        assert curve["y2_relegated_count"] <= curve["y2_eligible_count"], scope
        assert curve["y3_relegated_count"] <= curve["y3_eligible_count"], scope
        assert curve["y5_survived_count"] <= curve["y5_eligible_count"], scope

    # Relegation slot share: sum across eras == overall
    rel = summary["relegation_slot_share"]
    era_promo_sum = sum(v["promoted_relegated"] for v in rel["by_era"].values())
    era_total_sum = sum(v["total_relegated"] for v in rel["by_era"].values())
    assert era_promo_sum == rel["overall"]["promoted_relegated"]
    assert era_total_sum == rel["overall"]["total_relegated"]

    # Slot recycling: recycled_slots <= total_promotion_slots
    for lid, rec in summary["slot_recycling_by_league"].items():
        assert 0 <= rec["recycled_slots_count"] <= rec["total_promotion_slots"], lid
        assert 0.0 <= rec["slot_recycling_rate"] <= 1.0, lid

    # Tier 2 PPG quartiles cover all 281 spells
    q_counts = sum(q["count"] for q in summary["by_tier2_ppg_quartile"])
    assert q_counts == summary["overall"]["count"]

    # 5-yr window era counts sum to full 2006-2020 cohorts
    for era in ("2006-2010", "2011-2015", "2016-2020"):
        e_block = summary["outcome_5yr_window_by_era"][era]
        assert sum(e_block["counts"].values()) == e_block["count"]
        assert abs(sum(e_block["rates"].values()) - 1.0) < 0.01
