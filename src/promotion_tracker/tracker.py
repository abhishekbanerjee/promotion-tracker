"""Promoted-team identification, Y1 metrics, full spell tracking, and yo-yo analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .config import (
    BASELINE_START_YEAR,
    COHORT_START_YEARS,
    LAST_COHORT_YEAR,
    LEAGUE_BY_ID,
    LEAGUES,
    era_label,
    format_season_ascii,
)
from .normalize import ClubIdentity
from .parser import RawStandingRow


EUROPE_RANK = {
    "UCL": 4,
    "UEL": 3,
    "UEFA_CUP": 3,
    "UECL": 2,
    "INTERTOTO": 1,
    "NONE": 0,
}


@dataclass
class NormalizedStanding:
    tier: str
    league_id: str
    league_name: str
    country: str
    season: str
    start_year: int
    league_size: int
    position: int
    club_id: str
    club_name: str
    team_display_raw: str
    wiki_canonical_title: str
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int
    ppg: float
    points_footnote: bool
    relegated: bool
    wiki_relegated: bool
    wiki_promoted: bool
    wiki_playoff_winner: bool
    wiki_champion: bool
    europe_competition: str
    qualified_europe: bool
    qualification_note: str


@dataclass
class SpellSeasonEntry:
    season: str
    start_year: int
    year_of_spell: int
    league_size: int
    position: int
    position_pct: float
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int
    ppg: float
    relegated: bool
    qualified_europe: bool
    europe_competition: str
    qualification_note: str


@dataclass
class PromotedSpell:
    spell_id: str
    league_id: str
    league_name: str
    country: str
    promotion_season: str
    promotion_year: int
    era: str
    club_id: str
    club_name: str
    tier2_season: str
    tier2_position: int | None
    tier2_points: int | None
    tier2_played: int | None
    tier2_ppg: float | None
    promotion_method: str
    league_size: int
    # Immediate Y1 performance
    y1_position: int
    y1_position_pct: float
    y1_played: int
    y1_won: int
    y1_drawn: int
    y1_lost: int
    y1_goals_for: int
    y1_goals_against: int
    y1_goal_difference: int
    y1_points: int
    y1_ppg: float
    y1_relegated: bool
    y1_qualified_europe: bool
    y1_europe_competition: str
    y1_points_above_relegation: int | None
    y1_ppg_above_relegation: float | None
    y1_finish_band: str
    y1_qualification_note: str
    # Full spell trajectory
    spell_length_seasons: int
    spell_status: str  # "relegated" | "active"
    relegated_season: str | None
    best_position_in_spell: int
    best_position_season: str
    ever_qualified_europe_in_spell: bool
    first_europe_season: str | None
    best_europe_competition: str
    ever_qualified_europe_within_3y: bool
    ever_qualified_europe_within_5y: bool
    survived_y1: bool
    survived_y2: bool | None
    survived_y3: bool | None
    outcome_category: str
    outcome_5yr_window: str
    # Yo-yo context
    prior_promotions_in_window: int
    seasons_since_last_top_flight: int | None
    is_immediate_bounce_back: bool | None
    seasons: list[SpellSeasonEntry]

    def to_flat_dict(self) -> dict:
        d = asdict(self)
        d.pop("seasons", None)
        return d

    def to_nested_dict(self) -> dict:
        return asdict(self)


def build_normalized_standings(
    raw_rows: list[RawStandingRow],
    club_lookup: dict[tuple[str, str | None, str], ClubIdentity],
    extra_t1_rosters: dict[tuple[str, int], set[str]] | None = None,
) -> tuple[list[NormalizedStanding], list[NormalizedStanding]]:
    """Convert raw parsed rows into canonicalized top-flight and tier-2 standings."""
    # Group raw T1 club sets by (league_id, start_year) to verify ground-truth relegation
    t1_club_sets: dict[tuple[str, int], set[str]] = {}
    if extra_t1_rosters:
        for key, clubs in extra_t1_rosters.items():
            t1_club_sets[key] = set(clubs)
    size_counts: dict[tuple[str, str, int], int] = {}

    for r in raw_rows:
        ident = club_lookup[(r.league_id, r.wiki_club_title, r.team_display)]
        size_counts[(r.tier, r.league_id, r.start_year)] = (
            size_counts.get((r.tier, r.league_id, r.start_year), 0) + 1
        )
        if r.tier == "t1":
            t1_club_sets.setdefault((r.league_id, r.start_year), set()).add(ident.club_id)

    t1_standings: list[NormalizedStanding] = []
    t2_standings: list[NormalizedStanding] = []

    for r in raw_rows:
        lg = LEAGUE_BY_ID[r.league_id]
        ident = club_lookup[(r.league_id, r.wiki_club_title, r.team_display)]
        league_size = size_counts[(r.tier, r.league_id, r.start_year)]
        ppg = round(r.points / r.played, 3) if r.played > 0 else 0.0

        if r.tier == "t1":
            next_key = (r.league_id, r.start_year + 1)
            if next_key in t1_club_sets:
                relegated = ident.club_id not in t1_club_sets[next_key]
            else:
                relegated = r.wiki_relegated
        else:
            relegated = r.wiki_relegated

        rec = NormalizedStanding(
            tier=r.tier,
            league_id=r.league_id,
            league_name=lg.name,
            country=lg.country,
            season=r.season,
            start_year=r.start_year,
            league_size=league_size,
            position=r.position,
            club_id=ident.club_id,
            club_name=ident.club_name,
            team_display_raw=r.team_display,
            wiki_canonical_title=ident.wiki_canonical_title,
            played=r.played,
            won=r.won,
            drawn=r.drawn,
            lost=r.lost,
            goals_for=r.goals_for,
            goals_against=r.goals_against,
            goal_difference=r.goal_difference,
            points=r.points,
            ppg=ppg,
            points_footnote=r.points_footnote,
            relegated=relegated,
            wiki_relegated=r.wiki_relegated,
            wiki_promoted=r.wiki_promoted,
            wiki_playoff_winner=r.wiki_playoff_winner,
            wiki_champion=r.wiki_champion,
            europe_competition=r.europe_competition,
            qualified_europe=r.qualified_europe,
            qualification_note=r.qualification_note,
        )
        if r.tier == "t1":
            t1_standings.append(rec)
        else:
            t2_standings.append(rec)

    t1_standings.sort(key=lambda x: (x.league_id, x.start_year, x.position))
    t2_standings.sort(key=lambda x: (x.league_id, x.start_year, x.position))
    return t1_standings, t2_standings


def _classify_promotion_method(t2_row: NormalizedStanding | None) -> str:
    if t2_row is None:
        return "administrative"
    if t2_row.position == 1 or t2_row.wiki_champion:
        return "champion"
    note_low = t2_row.qualification_note.lower()
    if t2_row.wiki_playoff_winner or "play-off" in note_low or "playoff" in note_low:
        return "playoff_winner"
    if t2_row.wiki_promoted or t2_row.position in (2, 3):
        return "automatic"
    return "administrative"


def _compute_relegation_line(season_rows: list[NormalizedStanding]) -> tuple[int | None, float | None]:
    """Highest points and PPG among on-pitch relegated clubs (bottom 5 positions)."""
    league_size = len(season_rows)
    on_pitch_relegated = [
        r
        for r in season_rows
        if r.relegated and r.position >= league_size - 4
    ]
    pool = on_pitch_relegated or [r for r in season_rows if r.relegated]
    if not pool:
        return None, None
    return max(r.points for r in pool), max(r.ppg for r in pool)


def _y1_finish_band(row: NormalizedStanding) -> str:
    if row.relegated:
        return "relegated"
    if row.qualified_europe:
        return "europe"
    if row.position <= row.league_size // 2:
        return "top_half"
    return "lower_mid"


def classify_spell_outcome(
    *,
    y1_relegated: bool,
    ever_qualified_europe: bool,
    spell_status: str,
    spell_length: int,
    established_threshold: int = 4,
) -> str:
    """
    Classify a promoted spell into README.md's four outcome categories,
    plus 'in_progress' for right-censored recent active spells (<4 seasons, no Europe).
    """
    if y1_relegated:
        return "immediately_relegated"
    if ever_qualified_europe:
        return "overperformed"
    if spell_status == "relegated":
        if spell_length < established_threshold:
            return "survived_then_relegated"
        return "established_mid_table"
    # Active (still in top flight after 2025-26) and no Europe yet
    if spell_length >= established_threshold:
        return "established_mid_table"
    return "in_progress"


def classify_5yr_window_outcome(
    *,
    y1_relegated: bool,
    ever_qualified_europe_within_5y: bool,
    spell_status: str,
    spell_length: int,
    seasons: list[SpellSeasonEntry],
) -> str:
    """Fixed 5-season horizon outcome for unbiased cross-era comparisons."""
    if y1_relegated:
        return "immediately_relegated"
    if ever_qualified_europe_within_5y:
        return "overperformed"
    # Check if relegated in seasons 2..5
    for entry in seasons[:5]:
        if entry.relegated:
            return "survived_then_relegated"
    # Survived all 5 seasons without relegation or Europe
    if len(seasons) >= 5 and not seasons[4].relegated:
        return "established_mid_table"
    # Still active in 2025-26 with fewer than 5 observed seasons
    if spell_status == "active":
        return "right_censored"
    return "survived_then_relegated"


def build_promoted_spells(
    t1_standings: list[NormalizedStanding],
    t2_standings: list[NormalizedStanding],
) -> list[PromotedSpell]:
    """Identify every promoted team (2006-07 to 2025-26) and trace its full top-flight spell."""
    t1_by_ls: dict[tuple[str, int], dict[str, NormalizedStanding]] = {}
    t1_rows_by_ls: dict[tuple[str, int], list[NormalizedStanding]] = {}
    for row in t1_standings:
        t1_by_ls.setdefault((row.league_id, row.start_year), {})[row.club_id] = row
        t1_rows_by_ls.setdefault((row.league_id, row.start_year), []).append(row)

    t2_by_ls: dict[tuple[str, int], dict[str, NormalizedStanding]] = {}
    for row in t2_standings:
        t2_by_ls.setdefault((row.league_id, row.start_year), {})[row.club_id] = row

    # Track prior appearances in top flight per (league_id, club_id) to compute yo-yo bounce-backs
    t1_years_by_club: dict[tuple[str, str], list[int]] = {}
    for row in t1_standings:
        t1_years_by_club.setdefault((row.league_id, row.club_id), []).append(row.start_year)
    for k in t1_years_by_club:
        t1_years_by_club[k].sort()

    prior_promo_count: dict[tuple[str, str], int] = {}
    spells: list[PromotedSpell] = []

    for lg in LEAGUES:
        for y in COHORT_START_YEARS:
            prev_map = t1_by_ls[(lg.league_id, y - 1)]
            curr_map = t1_by_ls[(lg.league_id, y)]
            t2_prev_map = t2_by_ls[(lg.league_id, y - 1)]
            releg_line_pts, releg_line_ppg = _compute_relegation_line(
                t1_rows_by_ls[(lg.league_id, y)]
            )

            promoted_ids = sorted(
                set(curr_map.keys()) - set(prev_map.keys()),
                key=lambda cid: (
                    t2_prev_map[cid].position if cid in t2_prev_map else 99,
                    curr_map[cid].position,
                ),
            )

            for cid in promoted_ids:
                y1_row = curr_map[cid]
                t2_row = t2_prev_map.get(cid)
                promo_method = _classify_promotion_method(t2_row)

                # Trace consecutive seasons in top flight starting at year y
                spell_entries: list[SpellSeasonEntry] = []
                cur_y = y
                spell_status = "active"
                relegated_season: str | None = None

                while cur_y <= LAST_COHORT_YEAR:
                    s_map = t1_by_ls.get((lg.league_id, cur_y), {})
                    s_row = s_map.get(cid)
                    if s_row is None:
                        break
                    pos_pct = (
                        round((s_row.league_size - s_row.position) / (s_row.league_size - 1), 4)
                        if s_row.league_size > 1
                        else 0.0
                    )
                    spell_entries.append(
                        SpellSeasonEntry(
                            season=s_row.season,
                            start_year=cur_y,
                            year_of_spell=cur_y - y + 1,
                            league_size=s_row.league_size,
                            position=s_row.position,
                            position_pct=pos_pct,
                            played=s_row.played,
                            won=s_row.won,
                            drawn=s_row.drawn,
                            lost=s_row.lost,
                            goals_for=s_row.goals_for,
                            goals_against=s_row.goals_against,
                            goal_difference=s_row.goal_difference,
                            points=s_row.points,
                            ppg=s_row.ppg,
                            relegated=s_row.relegated,
                            qualified_europe=s_row.qualified_europe,
                            europe_competition=s_row.europe_competition,
                            qualification_note=s_row.qualification_note,
                        )
                    )
                    if s_row.relegated:
                        spell_status = "relegated"
                        relegated_season = s_row.season
                        break
                    cur_y += 1

                spell_len = len(spell_entries)
                best_entry = min(spell_entries, key=lambda e: (e.position, e.start_year))

                europe_entries = [e for e in spell_entries if e.qualified_europe]
                ever_europe = len(europe_entries) > 0
                first_europe_season = europe_entries[0].season if europe_entries else None
                best_europe_comp = (
                    max(
                        europe_entries,
                        key=lambda e: EUROPE_RANK.get(e.europe_competition, 0),
                    ).europe_competition
                    if europe_entries
                    else "NONE"
                )
                ever_europe_3y = any(e.qualified_europe for e in spell_entries[:3])
                ever_europe_5y = any(e.qualified_europe for e in spell_entries[:5])

                survived_y1 = not y1_row.relegated
                if y1_row.relegated:
                    survived_y2: bool | None = False
                    survived_y3: bool | None = False
                else:
                    if spell_len >= 2:
                        survived_y2 = not spell_entries[1].relegated
                    else:
                        survived_y2 = None  # promoted in 2025-26 and survived Y1

                    if survived_y2 is False:
                        survived_y3 = False
                    elif spell_len >= 3:
                        survived_y3 = not spell_entries[2].relegated
                    else:
                        survived_y3 = None

                outcome_cat = classify_spell_outcome(
                    y1_relegated=y1_row.relegated,
                    ever_qualified_europe=ever_europe,
                    spell_status=spell_status,
                    spell_length=spell_len,
                )
                outcome_5yr = classify_5yr_window_outcome(
                    y1_relegated=y1_row.relegated,
                    ever_qualified_europe_within_5y=ever_europe_5y,
                    spell_status=spell_status,
                    spell_length=spell_len,
                    seasons=spell_entries,
                )

                # Prior top-flight presence (in our 2005-06..2025-26 window).
                # Detecting an immediate bounce-back requires observing season (y - 2);
                # for 2006-07, season 2004-05 is outside our baseline window -> left-censored (None).
                earlier_t1_years = [
                    yr for yr in t1_years_by_club.get((lg.league_id, cid), []) if yr < y
                ]
                seasons_away = (y - max(earlier_t1_years) - 1) if earlier_t1_years else None
                if y - 2 < BASELINE_START_YEAR:
                    is_bounce_back: bool | None = None
                else:
                    is_bounce_back = seasons_away == 1

                prior_promos = prior_promo_count.get((lg.league_id, cid), 0)
                prior_promo_count[(lg.league_id, cid)] = prior_promos + 1

                y1_pos_pct = (
                    round((y1_row.league_size - y1_row.position) / (y1_row.league_size - 1), 4)
                    if y1_row.league_size > 1
                    else 0.0
                )
                pts_above_releg = (
                    y1_row.points - releg_line_pts if releg_line_pts is not None else None
                )
                ppg_above_releg = (
                    round(y1_row.ppg - releg_line_ppg, 3) if releg_line_ppg is not None else None
                )

                spells.append(
                    PromotedSpell(
                        spell_id=f"{lg.league_id}__{format_season_ascii(y)}__{cid}",
                        league_id=lg.league_id,
                        league_name=lg.name,
                        country=lg.country,
                        promotion_season=format_season_ascii(y),
                        promotion_year=y,
                        era=era_label(y),
                        club_id=cid,
                        club_name=y1_row.club_name,
                        tier2_season=format_season_ascii(y - 1),
                        tier2_position=t2_row.position if t2_row else None,
                        tier2_points=t2_row.points if t2_row else None,
                        tier2_played=t2_row.played if t2_row else None,
                        tier2_ppg=t2_row.ppg if t2_row else None,
                        promotion_method=promo_method,
                        league_size=y1_row.league_size,
                        y1_position=y1_row.position,
                        y1_position_pct=y1_pos_pct,
                        y1_played=y1_row.played,
                        y1_won=y1_row.won,
                        y1_drawn=y1_row.drawn,
                        y1_lost=y1_row.lost,
                        y1_goals_for=y1_row.goals_for,
                        y1_goals_against=y1_row.goals_against,
                        y1_goal_difference=y1_row.goal_difference,
                        y1_points=y1_row.points,
                        y1_ppg=y1_row.ppg,
                        y1_relegated=y1_row.relegated,
                        y1_qualified_europe=y1_row.qualified_europe,
                        y1_europe_competition=y1_row.europe_competition,
                        y1_points_above_relegation=pts_above_releg,
                        y1_ppg_above_relegation=ppg_above_releg,
                        y1_finish_band=_y1_finish_band(y1_row),
                        y1_qualification_note=y1_row.qualification_note,
                        spell_length_seasons=spell_len,
                        spell_status=spell_status,
                        relegated_season=relegated_season,
                        best_position_in_spell=best_entry.position,
                        best_position_season=best_entry.season,
                        ever_qualified_europe_in_spell=ever_europe,
                        first_europe_season=first_europe_season,
                        best_europe_competition=best_europe_comp,
                        ever_qualified_europe_within_3y=ever_europe_3y,
                        ever_qualified_europe_within_5y=ever_europe_5y,
                        survived_y1=survived_y1,
                        survived_y2=survived_y2,
                        survived_y3=survived_y3,
                        outcome_category=outcome_cat,
                        outcome_5yr_window=outcome_5yr,
                        prior_promotions_in_window=prior_promos,
                        seasons_since_last_top_flight=seasons_away,
                        is_immediate_bounce_back=is_bounce_back,
                        seasons=spell_entries,
                    )
                )

    return spells


def build_club_yoyo_summary(spells: list[PromotedSpell]) -> list[dict]:
    """Aggregate club-level promotion, immediate relegation, and yo-yo statistics."""
    by_club: dict[tuple[str, str], list[PromotedSpell]] = {}
    for sp in spells:
        by_club.setdefault((sp.league_id, sp.club_id), []).append(sp)

    rows: list[dict] = []
    for (league_id, club_id), club_spells in by_club.items():
        club_spells.sort(key=lambda s: s.promotion_year)
        n_promos = len(club_spells)
        n_imm_releg = sum(1 for s in club_spells if s.y1_relegated)
        n_bounce_backs = sum(1 for s in club_spells if s.is_immediate_bounce_back is True)
        n_relegations = sum(1 for s in club_spells if s.spell_status == "relegated")
        total_t1_seasons = sum(s.spell_length_seasons for s in club_spells)
        best_pos = min(s.best_position_in_spell for s in club_spells)
        avg_y1_pos = round(sum(s.y1_position for s in club_spells) / n_promos, 2)
        ever_europe = any(s.ever_qualified_europe_in_spell for s in club_spells)

        # Chronic yo-yo club: 3+ promotions in the 20-year window AND at least 2 relegations
        is_chronic_yoyo = n_promos >= 3 and n_relegations >= 2

        rows.append(
            {
                "league_id": league_id,
                "league_name": club_spells[0].league_name,
                "country": club_spells[0].country,
                "club_id": club_id,
                "club_name": club_spells[-1].club_name,
                "promotions_count": n_promos,
                "immediate_relegations_count": n_imm_releg,
                "immediate_relegation_rate": round(n_imm_releg / n_promos, 4),
                "total_relegations_from_spells": n_relegations,
                "immediate_bounce_backs_count": n_bounce_backs,
                "total_promoted_spell_seasons": total_t1_seasons,
                "avg_y1_position": avg_y1_pos,
                "best_position_overall": best_pos,
                "ever_qualified_europe": ever_europe,
                "is_chronic_yoyo": is_chronic_yoyo,
                "promotion_seasons": ";".join(s.promotion_season for s in club_spells),
            }
        )

    rows.sort(
        key=lambda r: (
            -r["promotions_count"],
            -r["immediate_relegations_count"],
            r["league_id"],
            r["club_name"],
        )
    )
    return rows
