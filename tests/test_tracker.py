"""Unit tests for spell tracking, outcome classification, right-censoring, and yo-yo logic."""

from promotion_tracker.normalize import ClubIdentity
from promotion_tracker.parser import RawStandingRow
from promotion_tracker.tracker import (
    SpellSeasonEntry,
    build_normalized_standings,
    classify_5yr_window_outcome,
    classify_spell_outcome,
)


def _entry(year: int, y_of_spell: int, *, relegated: bool = False, europe: bool = False) -> SpellSeasonEntry:
    return SpellSeasonEntry(
        season=f"{year}-{str(year+1)[-2:]}",
        start_year=year,
        year_of_spell=y_of_spell,
        league_size=20,
        position=19 if relegated else (6 if europe else 14),
        position_pct=0.05 if relegated else (0.74 if europe else 0.32),
        played=38,
        won=8 if relegated else 12,
        drawn=8,
        lost=22 if relegated else 18,
        goals_for=30,
        goals_against=60 if relegated else 45,
        goal_difference=-30 if relegated else -15,
        points=32 if relegated else 44,
        ppg=0.842 if relegated else 1.158,
        relegated=relegated,
        qualified_europe=europe,
        europe_competition="UEL" if europe else "NONE",
        qualification_note="",
    )


def test_classify_spell_outcome_categories():
    # Immediately relegated in Y1
    assert (
        classify_spell_outcome(
            y1_relegated=True,
            ever_qualified_europe=False,
            spell_status="relegated",
            spell_length=1,
        )
        == "immediately_relegated"
    )

    # Survived 2 or 3 seasons, then relegated -> survived_then_relegated
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=False,
            spell_status="relegated",
            spell_length=2,
        )
        == "survived_then_relegated"
    )
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=False,
            spell_status="relegated",
            spell_length=3,
        )
        == "survived_then_relegated"
    )

    # Stayed 4+ seasons without Europe -> established_mid_table (whether later relegated or still active)
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=False,
            spell_status="relegated",
            spell_length=5,
        )
        == "established_mid_table"
    )
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=False,
            spell_status="active",
            spell_length=4,
        )
        == "established_mid_table"
    )

    # Reached Europe -> overperformed (even if active with <4 seasons, e.g. Y1 Europe!)
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=True,
            spell_status="active",
            spell_length=1,
        )
        == "overperformed"
    )

    # Recent active club with <4 seasons and no Europe -> in_progress (honest right-censoring)
    assert (
        classify_spell_outcome(
            y1_relegated=False,
            ever_qualified_europe=False,
            spell_status="active",
            spell_length=2,
        )
        == "in_progress"
    )


def test_classify_5yr_window_outcome():
    # Stayed all 5 seasons without Europe -> established_mid_table
    five_ok = [_entry(2015 + i, i + 1) for i in range(5)]
    assert (
        classify_5yr_window_outcome(
            y1_relegated=False,
            ever_qualified_europe_within_5y=False,
            spell_status="active",
            spell_length=5,
            seasons=five_ok,
        )
        == "established_mid_table"
    )

    # Active with only 3 seasons -> right_censored
    three_ok = [_entry(2023 + i, i + 1) for i in range(3)]
    assert (
        classify_5yr_window_outcome(
            y1_relegated=False,
            ever_qualified_europe_within_5y=False,
            spell_status="active",
            spell_length=3,
            seasons=three_ok,
        )
        == "right_censored"
    )

    # Relegated in Y4 -> survived_then_relegated in 5-year window
    releg_y4 = [_entry(2015 + i, i + 1, relegated=(i == 3)) for i in range(4)]
    assert (
        classify_5yr_window_outcome(
            y1_relegated=False,
            ever_qualified_europe_within_5y=False,
            spell_status="relegated",
            spell_length=4,
            seasons=releg_y4,
        )
        == "survived_then_relegated"
    )


def test_build_normalized_standings_uses_extra_t1_rosters():
    def _row(pos: int, name: str, wiki_rel: bool) -> RawStandingRow:
        return RawStandingRow(
            tier="t1",
            league_id="premier_league",
            season="2025-26",
            start_year=2025,
            position=pos,
            team_display=name,
            wiki_club_title=name,
            status_flags=("R",) if wiki_rel else (),
            played=38,
            won=10,
            drawn=10,
            lost=18,
            goals_for=40,
            goals_against=55,
            goal_difference=-15,
            points=40,
            points_footnote=False,
            qualification_note="",
            wiki_relegated=wiki_rel,
            wiki_promoted=False,
            wiki_playoff_winner=False,
            wiki_champion=False,
            europe_competition="NONE",
            qualified_europe=False,
        )

    rows = [_row(17, "Safe FC", False), _row(18, "Dropped FC", True)]
    lookup = {
        ("premier_league", "Safe FC", "Safe FC"): ClubIdentity("safe_fc", "Safe FC", "Safe FC", 1),
        ("premier_league", "Dropped FC", "Dropped FC"): ClubIdentity("dropped_fc", "Dropped FC", "Dropped FC", 2),
    }

    # Simulate an administrative reprieve where Dropped FC stayed in 2026-27 while Safe FC was expelled
    t1, _ = build_normalized_standings(
        rows,
        lookup,
        extra_t1_rosters={("premier_league", 2026): {"dropped_fc"}},
    )
    by_id = {r.club_id: r for r in t1}
    assert by_id["safe_fc"].relegated is True
    assert by_id["dropped_fc"].relegated is False

