"""End-to-end orchestration pipeline: fetch -> parse -> normalize -> track -> validate -> export."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .analyze import compute_summary_metrics
from .config import (
    LEAGUES,
    NEXT_ROSTER_YEAR,
    PROCESSED_DATA_DIR,
    T1_START_YEARS,
    T2_START_YEARS,
    format_season_ascii,
)
from .fetcher import fetch_all_sources, resolve_wiki_redirects, wiki_cache_path
from .normalize import build_club_registry
from .parser import RawStandingRow, parse_standings_html
from .tracker import (
    build_club_yoyo_summary,
    build_normalized_standings,
    build_promoted_spells,
)
from .validate import validate_dataset


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_all_cached_tables() -> tuple[list[RawStandingRow], list[RawStandingRow]]:
    """Parse completed T1/T2 cached Wikipedia pages plus ongoing next-season roster pages."""
    all_rows: list[RawStandingRow] = []
    next_roster_rows: list[RawStandingRow] = []
    for lg in LEAGUES:
        for y in T1_START_YEARS:
            cache_file = wiki_cache_path("t1", lg.league_id, y)
            if not cache_file.exists():
                raise FileNotFoundError(
                    f"Missing cached Wikipedia page {cache_file}. Run 'fetch' first."
                )
            html = json.loads(cache_file.read_text(encoding="utf-8"))["parse"]["text"]["*"]
            all_rows.extend(
                parse_standings_html(
                    html,
                    tier="t1",
                    league_id=lg.league_id,
                    season=format_season_ascii(y),
                    start_year=y,
                )
            )
        roster_cache = wiki_cache_path("t1_roster", lg.league_id, NEXT_ROSTER_YEAR)
        if roster_cache.exists():
            html = json.loads(roster_cache.read_text(encoding="utf-8"))["parse"]["text"]["*"]
            next_roster_rows.extend(
                parse_standings_html(
                    html,
                    tier="t1",
                    league_id=lg.league_id,
                    season=format_season_ascii(NEXT_ROSTER_YEAR),
                    start_year=NEXT_ROSTER_YEAR,
                )
            )
        for y in T2_START_YEARS:
            cache_file = wiki_cache_path("t2", lg.league_id, y)
            if not cache_file.exists():
                raise FileNotFoundError(
                    f"Missing cached Wikipedia page {cache_file}. Run 'fetch' first."
                )
            html = json.loads(cache_file.read_text(encoding="utf-8"))["parse"]["text"]["*"]
            all_rows.extend(
                parse_standings_html(
                    html,
                    tier="t2",
                    league_id=lg.league_id,
                    season=format_season_ascii(y),
                    start_year=y,
                )
            )
    return all_rows, next_roster_rows


def run_build(output_dir: Path | None = None, fetch_if_missing: bool = False) -> dict:
    """Build all processed CSV/JSON datasets and validation/summary reports."""
    out = output_dir or PROCESSED_DATA_DIR
    if fetch_if_missing:
        fetch_all_sources(force=False)

    raw_rows, next_roster_rows = parse_all_cached_tables()
    combined_rows = raw_rows + next_roster_rows
    wiki_titles = [r.wiki_club_title for r in combined_rows if r.wiki_club_title]
    redirect_map = resolve_wiki_redirects(wiki_titles)
    club_lookup, _ = build_club_registry(combined_rows, redirect_map)

    extra_t1_rosters: dict[tuple[str, int], set[str]] = {}
    for r in next_roster_rows:
        ident = club_lookup[(r.league_id, r.wiki_club_title, r.team_display)]
        extra_t1_rosters.setdefault((r.league_id, r.start_year), set()).add(ident.club_id)

    t1_standings, t2_standings = build_normalized_standings(
        raw_rows, club_lookup, extra_t1_rosters=extra_t1_rosters
    )
    spells = build_promoted_spells(t1_standings, t2_standings)
    club_yoyo = build_club_yoyo_summary(spells)
    validation = validate_dataset(
        t1_standings, t2_standings, spells, extra_t1_rosters=extra_t1_rosters
    )
    summary = compute_summary_metrics(spells, club_yoyo, t1_standings)

    _write_csv(out / "league_standings.csv", [asdict(r) for r in t1_standings])
    _write_csv(out / "tier2_standings.csv", [asdict(r) for r in t2_standings])
    _write_csv(out / "promoted_spells.csv", [s.to_flat_dict() for s in spells])
    _write_json(out / "promoted_spells.json", [s.to_nested_dict() for s in spells])
    _write_csv(out / "club_yoyo_summary.csv", club_yoyo)
    _write_json(out / "summary_metrics.json", summary)
    _write_json(out / "validation_report.json", validation)

    return {
        "output_dir": str(out),
        "validation": validation,
        "summary": summary,
    }
