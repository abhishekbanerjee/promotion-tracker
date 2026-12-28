"""Configuration for leagues, seasons, and public data sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class LeagueConfig:
    league_id: str
    name: str
    country: str
    tier2_name: str
    football_data_t1_code: str
    football_data_t2_code: str
    wiki_t1_title_fn: Callable[[int], str]
    wiki_t2_title_fn: Callable[[int], str]


def format_season_wiki(start_year: int) -> str:
    """Format start year 2006 -> '2006–07' (Wikipedia en-dash style)."""
    return f"{start_year}\u2013{str(start_year + 1)[-2:]}"


def format_season_ascii(start_year: int) -> str:
    """Format start year 2006 -> '2006-07' (ASCII hyphen style for CSV/JSON)."""
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def format_season_fd(start_year: int) -> str:
    """Format start year 2006 -> '0607' (football-data.co.uk path format)."""
    return f"{str(start_year)[-2:]}{str(start_year + 1)[-2:]}"


def era_label(start_year: int) -> str:
    """Group promotion seasons (2006-07 to 2025-26) into four 5-season eras."""
    if start_year <= 2010:
        return "2006-2010"
    if start_year <= 2015:
        return "2011-2015"
    if start_year <= 2020:
        return "2016-2020"
    return "2021-2025"


LEAGUES: tuple[LeagueConfig, ...] = (
    LeagueConfig(
        league_id="premier_league",
        name="Premier League",
        country="England",
        tier2_name="Championship",
        football_data_t1_code="E0",
        football_data_t2_code="E1",
        wiki_t1_title_fn=lambda y: f"{format_season_wiki(y)} Premier League",
        wiki_t2_title_fn=lambda y: (
            f"{format_season_wiki(y)} Football League Championship"
            if y < 2016
            else f"{format_season_wiki(y)} EFL Championship"
        ),
    ),
    LeagueConfig(
        league_id="la_liga",
        name="La Liga",
        country="Spain",
        tier2_name="Segunda División",
        football_data_t1_code="SP1",
        football_data_t2_code="SP2",
        wiki_t1_title_fn=lambda y: f"{format_season_wiki(y)} La Liga",
        wiki_t2_title_fn=lambda y: f"{format_season_wiki(y)} Segunda División",
    ),
    LeagueConfig(
        league_id="bundesliga",
        name="Bundesliga",
        country="Germany",
        tier2_name="2. Bundesliga",
        football_data_t1_code="D1",
        football_data_t2_code="D2",
        wiki_t1_title_fn=lambda y: f"{format_season_wiki(y)} Bundesliga",
        wiki_t2_title_fn=lambda y: f"{format_season_wiki(y)} 2. Bundesliga",
    ),
    LeagueConfig(
        league_id="serie_a",
        name="Serie A",
        country="Italy",
        tier2_name="Serie B",
        football_data_t1_code="I1",
        football_data_t2_code="I2",
        wiki_t1_title_fn=lambda y: f"{format_season_wiki(y)} Serie A",
        wiki_t2_title_fn=lambda y: f"{format_season_wiki(y)} Serie B",
    ),
    LeagueConfig(
        league_id="ligue_1",
        name="Ligue 1",
        country="France",
        tier2_name="Ligue 2",
        football_data_t1_code="F1",
        football_data_t2_code="F2",
        wiki_t1_title_fn=lambda y: f"{format_season_wiki(y)} Ligue 1",
        wiki_t2_title_fn=lambda y: f"{format_season_wiki(y)} Ligue 2",
    ),
)

LEAGUE_BY_ID: dict[str, LeagueConfig] = {lg.league_id: lg for lg in LEAGUES}

# Two baseline top-flight seasons (2004-05 and 2005-06) are fetched so that:
#  - 2005-06 verifies 2006-07 promotions via exact roster set difference, and
#  - 2004-05 makes immediate bounce-backs (relegated in y-2, promoted in y) observable
#    for all 20 cohorts (2006-07 through 2025-26) with zero left-censoring.
BASELINE_START_YEAR = 2004
FIRST_COHORT_YEAR = 2006
LAST_COHORT_YEAR = 2025  # 2025-26 completed season
# Ongoing season (2026-27) whose club rosters are locked; used strictly to verify
# 2025-26 relegations by next-season presence (never exported as completed standings).
NEXT_ROSTER_YEAR = LAST_COHORT_YEAR + 1

T1_START_YEARS = list(range(BASELINE_START_YEAR, LAST_COHORT_YEAR + 1))  # 2004..2025 (22 seasons)
T2_START_YEARS = list(range(FIRST_COHORT_YEAR - 1, LAST_COHORT_YEAR))    # 2005..2024 (20 seasons)
COHORT_START_YEARS = list(range(FIRST_COHORT_YEAR, LAST_COHORT_YEAR + 1))  # 2006..2025 (20 seasons)

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = REPO_ROOT / "data" / "processed"
WIKI_CACHE_DIR = RAW_DATA_DIR / "wikipedia"
FD_CACHE_DIR = RAW_DATA_DIR / "football_data"

WIKI_API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "PromotionTracker/0.1 (https://github.com/abhishekbanerjee/promotion-tracker; historical football research)"
