"""Unit tests for canonical club identity normalization."""

from promotion_tracker.normalize import build_club_registry
from promotion_tracker.parser import RawStandingRow


def _raw_row(
    *,
    league_id: str = "premier_league",
    start_year: int = 2024,
    team_display: str,
    wiki_club_title: str | None,
) -> RawStandingRow:
    return RawStandingRow(
        tier="t1",
        league_id=league_id,
        season=f"{start_year}-{str(start_year + 1)[-2:]}",
        start_year=start_year,
        position=10,
        team_display=team_display,
        wiki_club_title=wiki_club_title,
        status_flags=(),
        played=38,
        won=12,
        drawn=12,
        lost=14,
        goals_for=40,
        goals_against=45,
        goal_difference=-5,
        points=48,
        points_footnote=False,
        qualification_note="",
        wiki_relegated=False,
        wiki_promoted=False,
        wiki_playoff_winner=False,
        wiki_champion=False,
        europe_competition="NONE",
        qualified_europe=False,
    )


def test_build_club_registry_merges_redirects_and_picks_latest_display_name():
    rows = [
        _raw_row(start_year=2009, team_display="Wolves", wiki_club_title="Wolverhampton Wanderers"),
        _raw_row(
            start_year=2024,
            team_display="Wolverhampton Wanderers",
            wiki_club_title="Wolverhampton Wanderers F.C.",
        ),
        _raw_row(
            start_year=2024,
            league_id="la_liga",
            team_display="Real Sociedad B",
            wiki_club_title="Real Sociedad B",
        ),
        _raw_row(
            start_year=2024,
            league_id="la_liga",
            team_display="Real Sociedad",
            wiki_club_title="Real Sociedad",
        ),
    ]
    redirect_map = {
        "Wolverhampton Wanderers": {
            "pageid": 1001,
            "canonical_title": "Wolverhampton Wanderers F.C.",
            "missing": False,
        },
        "Wolverhampton Wanderers F.C.": {
            "pageid": 1001,
            "canonical_title": "Wolverhampton Wanderers F.C.",
            "missing": False,
        },
        "Real Sociedad": {"pageid": 2001, "canonical_title": "Real Sociedad", "missing": False},
        "Real Sociedad B": {"pageid": 2002, "canonical_title": "Real Sociedad B", "missing": False},
    }

    lookup, by_id = build_club_registry(rows, redirect_map)
    id_old = lookup[("premier_league", "Wolverhampton Wanderers", "Wolves")]
    id_new = lookup[("premier_league", "Wolverhampton Wanderers F.C.", "Wolverhampton Wanderers")]

    assert id_old.club_id == id_new.club_id
    assert id_new.club_name == "Wolverhampton Wanderers"
    assert len(by_id) == 3  # Wolves + Real Sociedad + Real Sociedad B
    assert (
        lookup[("la_liga", "Real Sociedad", "Real Sociedad")].club_id
        != lookup[("la_liga", "Real Sociedad B", "Real Sociedad B")].club_id
    )
