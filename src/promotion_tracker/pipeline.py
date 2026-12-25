"""End-to-end orchestration pipeline: fetch -> parse -> normalize -> track -> validate -> export."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .analyze import compute_summary_metrics
from .config import (
    LEAGUES,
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


def parse_all_cached_tables() -> list[RawStandingRow]:
    """Parse all 105 top-flight and 100 tier-2 cached Wikipedia HTML pages."""
    all_rows: list[RawStandingRow] = []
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
    return all_rows


def run_build(output_dir: Path | None = None, fetch_if_missing: bool = False) -> dict:
    """Build all processed CSV/JSON datasets and validation/summary reports."""
    out = output_dir or PROCESSED_DATA_DIR
    if fetch_if_missing:
        fetch_all_sources(force=False)

    raw_rows = parse_all_cached_tables()
    wiki_titles = [r.wiki_club_title for r in raw_rows if r.wiki_club_title]
    redirect_map = resolve_wiki_redirects(wiki_titles)
    club_lookup, _ = build_club_registry(raw_rows, redirect_map)

    t1_standings, t2_standings = build_normalized_standings(raw_rows, club_lookup)
    spells = build_promoted_spells(t1_standings, t2_standings)
    club_yoyo = build_club_yoyo_summary(spells)
    validation = validate_dataset(t1_standings, t2_standings, spells)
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
