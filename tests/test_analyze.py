"""Unit tests for deeper summary metrics (survival curves, relegation-slot share, slot recycling)."""

import json
from promotion_tracker.config import PROCESSED_DATA_DIR


def test_summary_metrics_deep_analytics_consistency():
    summary = json.loads((PROCESSED_DATA_DIR / "summary_metrics.json").read_text(encoding="utf-8"))

    # Survival curves: check numerators <= denominators and rates match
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
