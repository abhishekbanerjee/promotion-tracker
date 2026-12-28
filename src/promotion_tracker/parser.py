"""HTML parser for Wikipedia league standings tables (top flight and tier 2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote

from bs4 import BeautifulSoup, NavigableString, Tag


@dataclass
class RawStandingRow:
    tier: str  # "t1" or "t2"
    league_id: str
    season: str
    start_year: int
    position: int
    team_display: str
    wiki_club_title: str | None
    status_flags: tuple[str, ...]
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int
    points_footnote: bool
    qualification_note: str
    wiki_relegated: bool
    wiki_promoted: bool
    wiki_playoff_winner: bool
    wiki_champion: bool
    europe_competition: str  # UCL, UEL, UECL, UEFA_CUP, INTERTOTO, NONE
    qualified_europe: bool  # True for major UEFA competitions (UCL/UEL/UECL/UEFA_CUP)


_STATUS_TOKEN_RE = re.compile(r"\(([A-Z,\s]+)\)\s*$")
_INT_CLEAN_RE = re.compile(r"[^\d\-]")
_SKIP_TAGS = frozenset({"style", "script", "sup"})


def _extract_clean_text(node: Tag | None, *, skip_navbar: bool = False) -> str:
    """Extract clean cell text without re-parsing HTML via BeautifulSoup."""
    if node is None:
        return ""
    parts: list[str] = []

    def _walk(cur: Tag) -> None:
        for child in cur.children:
            if isinstance(child, NavigableString):
                txt = str(child)
                if txt:
                    parts.append(txt)
            elif isinstance(child, Tag):
                if child.name in _SKIP_TAGS:
                    continue
                if skip_navbar:
                    classes = child.get("class") or ()
                    if any(cls == "navbar" for cls in classes):
                        continue
                _walk(child)

    _walk(node)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _clean_header_text(cell: Tag) -> str:
    text = _extract_clean_text(cell, skip_navbar=True)
    # Strip trailing 'v t e' if navbar wasn't marked with class="navbar"
    return re.sub(r"\s*v\s*t\s*e\s*$", "", text, flags=re.I).strip()


def _safe_span(raw: object) -> int:
    if raw is None:
        return 1
    try:
        val = int(float(str(raw).strip()))
        return max(1, val)
    except (ValueError, TypeError):
        return 1


def _expand_table_grid(table: Tag) -> list[list[Tag | None]]:
    """Expand HTML table cells accounting for rowspan and colspan."""
    grid: list[list[Tag | None]] = []
    for r_idx, tr in enumerate(table.find_all("tr", recursive=False) or table.find_all("tr")):
        # Avoid nested tables inside cells
        if tr.find_parent("table") is not table:
            continue
        while len(grid) <= r_idx:
            grid.append([])
        row = grid[r_idx]
        c_idx = 0
        for cell in tr.find_all(["th", "td"], recursive=False):
            while c_idx < len(row) and row[c_idx] is not None:
                c_idx += 1
            rowspan = _safe_span(cell.get("rowspan"))
            colspan = _safe_span(cell.get("colspan"))
            for dr in range(rowspan):
                while len(grid) <= r_idx + dr:
                    grid.append([])
                target_row = grid[r_idx + dr]
                while len(target_row) < c_idx + colspan:
                    target_row.append(None)
                for dc in range(colspan):
                    if target_row[c_idx + dc] is None:
                        target_row[c_idx + dc] = cell
            c_idx += colspan
    return grid


def _find_standings_table(soup: BeautifulSoup) -> tuple[list[list[Tag | None]], dict[str, int]]:
    """Locate the main league standings table and return its expanded grid + column map."""
    candidates: list[tuple[int, list[list[Tag | None]], dict[str, int]]] = []

    for table in soup.find_all("table", class_=lambda c: c and "wikitable" in c):
        grid = _expand_table_grid(table)
        if len(grid) < 16 or len(grid) > 30:
            continue
        header_row = grid[0]
        headers = [_clean_header_text(c).lower() if c else "" for c in header_row]
        col_map: dict[str, int] = {}
        for idx, h in enumerate(headers):
            if h in {"pos", "pos.", "#"} and "pos" not in col_map:
                col_map["pos"] = idx
            elif (h.startswith("team") or h.startswith("club")) and "team" not in col_map:
                col_map["team"] = idx
            elif h in {"pld", "p", "gp", "m"} and "pld" not in col_map:
                col_map["pld"] = idx
            elif h == "w" and "w" not in col_map:
                col_map["w"] = idx
            elif h == "d" and "d" not in col_map:
                col_map["d"] = idx
            elif h == "l" and "l" not in col_map:
                col_map["l"] = idx
            elif h in {"gf", "f"} and "gf" not in col_map:
                col_map["gf"] = idx
            elif h in {"ga", "a"} and "ga" not in col_map:
                col_map["ga"] = idx
            elif h == "gd" and "gd" not in col_map:
                col_map["gd"] = idx
            elif h in {"pts", "points"} and "pts" not in col_map:
                col_map["pts"] = idx
            elif any(k in h for k in ("qualification", "relegation", "promotion")) and "qual" not in col_map:
                col_map["qual"] = idx

        required = {"pos", "team", "pld", "w", "d", "l", "gf", "ga", "pts"}
        if not required.issubset(col_map.keys()):
            continue

        # Count valid numeric position rows
        valid_rows = 0
        for row in grid[1:]:
            if col_map["pos"] < len(row) and row[col_map["pos"]] is not None:
                pos_txt = _clean_cell_text(row[col_map["pos"]])
                if pos_txt.isdigit():
                    valid_rows += 1
        if 16 <= valid_rows <= 26:
            # Prefer tables that have qualification column and standard team count (18-24)
            score = valid_rows + (100 if "qual" in col_map else 0)
            candidates.append((score, grid, col_map))

    if not candidates:
        raise ValueError("Could not find main league standings wikitable in HTML")

    # Pick the first highest-scoring table (main league table appears before auxiliary tables)
    candidates.sort(key=lambda x: -x[0])
    _, best_grid, best_col_map = candidates[0]
    return best_grid, best_col_map


def _clean_cell_text(cell: Tag | None) -> str:
    return _extract_clean_text(cell, skip_navbar=False)


def _parse_int(cell: Tag | None) -> tuple[int, bool]:
    if cell is None:
        raise ValueError("Missing numeric cell")
    has_footnote = cell.find("sup") is not None
    txt = _clean_cell_text(cell)
    txt = txt.replace("\u2212", "-").replace("\u2013", "-").replace("+", "")
    cleaned = _INT_CLEAN_RE.sub("", txt)
    if not cleaned or cleaned == "-":
        raise ValueError(f"Could not parse integer from cell text: {txt!r}")
    return int(cleaned), has_footnote


def _extract_club_link_and_flags(cell: Tag) -> tuple[str, str | None, tuple[str, ...]]:
    """Extract clean club name, canonical Wikipedia link target, and status flags like (C, P, R)."""
    wiki_title: str | None = None
    for a in cell.find_all("a", href=True):
        href: str = a["href"]
        if not href.startswith("/wiki/"):
            continue
        target = href[len("/wiki/") :]
        if ":" in target:  # skip File:, Help:, Category:, etc.
            continue
        # Strip anchor fragment if any
        target = target.split("#", 1)[0]
        wiki_title = unquote(target).replace("_", " ").strip()
        break

    raw_text = _clean_cell_text(cell)
    flags: list[str] = []
    m = _STATUS_TOKEN_RE.search(raw_text)
    if m:
        tokens = [tok.strip() for tok in m.group(1).split(",") if tok.strip()]
        if all(len(tok) == 1 and tok.isalpha() for tok in tokens):
            flags = tokens
            raw_text = raw_text[: m.start()].strip()

    # Clean stray trailing commas/brackets or non-breaking spaces
    team_name = re.sub(r"\s+", " ", raw_text).strip(" \u00a0,")
    return team_name, wiki_title, tuple(flags)


def _classify_europe(qual_note: str) -> tuple[str, bool]:
    """Classify European qualification from Wikipedia's Qualification/relegation column."""
    low = qual_note.lower()
    if not low:
        return "NONE", False

    # Check if the club was explicitly barred/ineligible from Europe
    ineligible_phrases = (
        "excluded from european",
        "ineligible for european",
        "excluded from uefa",
        "banned from uefa",
        "banned from european",
        "failed to obtain a uefa",
        "not granted a uefa",
    )
    if any(p in low for p in ineligible_phrases):
        return "NONE", False

    # Priority order: highest UEFA tier first
    if "champions league" in low:
        return "UCL", True
    if "europa league" in low:
        return "UEL", True
    if "conference league" in low:
        return "UECL", True
    if "uefa cup" in low:
        return "UEFA_CUP", True
    if "intertoto" in low:
        return "INTERTOTO", False
    return "NONE", False


def _is_wiki_relegated(status_flags: tuple[str, ...], qual_note: str) -> bool:
    if "R" in status_flags or "D" in status_flags:
        return True
    low = qual_note.lower()
    if "relegation play-off" in low or "relegation playoff" in low or "relegation tie" in low:
        # Playoff participants are only relegated if marked (R) — verified separately via next-season roster.
        return False
    if "relegated" in low or "relegation to" in low or "expelled" in low or "demoted" in low:
        return True
    return False


def _is_wiki_promoted(status_flags: tuple[str, ...], qual_note: str) -> bool:
    if "P" in status_flags:
        return True
    low = qual_note.lower()
    if "promotion play-off" in low or "promotion playoff" in low:
        return "O" in status_flags
    if "promotion to" in low or "promoted to" in low:
        return True
    return False


def parse_standings_html(
    html: str,
    *,
    tier: str,
    league_id: str,
    season: str,
    start_year: int,
) -> list[RawStandingRow]:
    """Parse a Wikipedia season page's rendered HTML into structured standings rows."""
    soup = BeautifulSoup(html, "lxml")
    grid, col_map = _find_standings_table(soup)

    rows: list[RawStandingRow] = []
    for tr_cells in grid[1:]:
        pos_cell = tr_cells[col_map["pos"]] if col_map["pos"] < len(tr_cells) else None
        if pos_cell is None:
            continue
        pos_text = _clean_cell_text(pos_cell)
        if not pos_text.isdigit():
            continue
        position = int(pos_text)

        team_cell = tr_cells[col_map["team"]]
        if team_cell is None:
            continue
        team_display, wiki_club_title, status_flags = _extract_club_link_and_flags(team_cell)

        played, _ = _parse_int(tr_cells[col_map["pld"]])
        won, _ = _parse_int(tr_cells[col_map["w"]])
        drawn, _ = _parse_int(tr_cells[col_map["d"]])
        lost, _ = _parse_int(tr_cells[col_map["l"]])
        gf, _ = _parse_int(tr_cells[col_map["gf"]])
        ga, _ = _parse_int(tr_cells[col_map["ga"]])
        if "gd" in col_map and col_map["gd"] < len(tr_cells) and tr_cells[col_map["gd"]] is not None:
            gd, _ = _parse_int(tr_cells[col_map["gd"]])
        else:
            gd = gf - ga
        points, pts_footnote = _parse_int(tr_cells[col_map["pts"]])

        qual_cell = (
            tr_cells[col_map["qual"]]
            if "qual" in col_map and col_map["qual"] < len(tr_cells)
            else None
        )
        qual_note = _clean_cell_text(qual_cell) if qual_cell is not None else ""
        if points != 3 * won + drawn and not pts_footnote:
            # Wikipedia sometimes attaches points-deduction footnotes to the Team or Qualification cell.
            if team_cell.find("sup") is not None or (
                qual_cell is not None and qual_cell.find("sup") is not None
            ):
                pts_footnote = True

        europe_comp, qualified_europe = _classify_europe(qual_note) if tier == "t1" else ("NONE", False)
        wiki_relegated = _is_wiki_relegated(status_flags, qual_note)
        wiki_promoted = _is_wiki_promoted(status_flags, qual_note) if tier == "t2" else False

        rows.append(
            RawStandingRow(
                tier=tier,
                league_id=league_id,
                season=season,
                start_year=start_year,
                position=position,
                team_display=team_display,
                wiki_club_title=wiki_club_title,
                status_flags=status_flags,
                played=played,
                won=won,
                drawn=drawn,
                lost=lost,
                goals_for=gf,
                goals_against=ga,
                goal_difference=gd,
                points=points,
                points_footnote=pts_footnote,
                qualification_note=qual_note,
                wiki_relegated=wiki_relegated,
                wiki_promoted=wiki_promoted,
                wiki_playoff_winner="O" in status_flags,
                wiki_champion="C" in status_flags,
                europe_competition=europe_comp,
                qualified_europe=qualified_europe,
            )
        )

    if not rows:
        raise ValueError(f"Parsed 0 rows for {tier} {league_id} {season}")
    return rows
