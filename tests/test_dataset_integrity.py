"""End-to-end integrity tests on the generated processed CSV and JSON datasets."""

import csv
import json
from pathlib import Path

from promotion_tracker.config import PROCESSED_DATA_DIR


def _read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_validation_report_passes():
    report = json.loads((PROCESSED_DATA_DIR / "validation_report.json").read_text(encoding="utf-8"))
    assert report["passed"] is True, f"Validation failed: {report['errors']}"
    assert report["summary"]["errors_count"] == 0
    assert report["summary"]["warnings_count"] == 0
    assert report["summary"]["roster_verified_t1_seasons"] == 110
    assert report["summary"]["wiki_vs_actual_relegation_diffs_count"] == 0
    assert report["summary"]["missing_tier2_joins_count"] == 0
    assert report["summary"]["football_data_seasons_checked"] == 110


def test_promoted_spells_csv_and_json_parity():
    csv_rows = _read_csv(PROCESSED_DATA_DIR / "promoted_spells.csv")
    json_rows = json.loads((PROCESSED_DATA_DIR / "promoted_spells.json").read_text(encoding="utf-8"))

    assert len(csv_rows) == len(json_rows)
    assert len(csv_rows) >= 280  # ~290 promoted spells across 5 leagues x 20 seasons

    seen_ids = set()
    for r_csv, r_json in zip(csv_rows, json_rows):
        sid = r_csv["spell_id"]
        assert sid == r_json["spell_id"]
        assert sid not in seen_ids
        seen_ids.add(sid)

        assert int(r_csv["spell_length_seasons"]) == len(r_json["seasons"])
        assert int(r_csv["y1_position"]) == r_json["seasons"][0]["position"]
        assert r_json["outcome_category"] in {
            "immediately_relegated",
            "survived_then_relegated",
            "established_mid_table",
            "overperformed",
            "in_progress",
        }
        assert r_json["promotion_method"] in {
            "champion",
            "automatic",
            "playoff_winner",
            "administrative",
        }


def test_standings_and_yoyo_files_exist_and_nonempty():
    t1 = _read_csv(PROCESSED_DATA_DIR / "league_standings.csv")
    t2 = _read_csv(PROCESSED_DATA_DIR / "tier2_standings.csv")
    yoyo = _read_csv(PROCESSED_DATA_DIR / "club_yoyo_summary.csv")
    summary = json.loads((PROCESSED_DATA_DIR / "summary_metrics.json").read_text(encoding="utf-8"))

    # 110 top-flight seasons (2004-05..2025-26): PL(22*20)+LL(22*20)+BL(22*18)+SA(22*20)+L1(19*20+3*18) = 2150
    assert len(t1) == 2150
    assert len(t2) >= 2000
    assert len(yoyo) >= 100
    assert len(summary["by_league"]) == 5
    assert len(summary["by_era"]) == 4
    assert len(summary["by_season"]) == 20
    assert len(summary["survival_curves"]["by_league"]) == 5
    assert summary["relegation_slot_share"]["overall"]["total_relegated"] > 250
    assert len(summary["slot_recycling_by_league"]) == 5
    assert len(summary["by_league_and_promotion_method"]) == 5
    assert len(summary["by_tier2_ppg_quartile"]) == 4
    assert len(summary["outcome_5yr_window_by_era"]) == 3
    assert len(summary["top_overperformers"]) >= 15
