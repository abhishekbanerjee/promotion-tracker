"""Cached HTTP fetchers for Wikipedia season tables, club redirects, and football-data.co.uk."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable

import requests

from .config import (
    FD_CACHE_DIR,
    LEAGUES,
    LeagueConfig,
    NEXT_ROSTER_YEAR,
    T1_START_YEARS,
    T2_START_YEARS,
    USER_AGENT,
    WIKI_API_URL,
    WIKI_CACHE_DIR,
    format_season_ascii,
    format_season_fd,
)


_THREAD_LOCAL = threading.local()


def _make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _get_thread_session() -> requests.Session:
    sess = getattr(_THREAD_LOCAL, "session", None)
    if sess is None:
        sess = _make_session()
        _THREAD_LOCAL.session = sess
    return sess


def _get_with_retry(
    url: str,
    *,
    params: dict | None = None,
    session: requests.Session | None = None,
    max_attempts: int = 8,
    timeout: int = 30,
    label: str = "",
) -> requests.Response:
    """GET a URL with HTTP 429 Retry-After handling and exponential backoff."""
    sess = session or _get_thread_session()
    desc = label or url
    last_err: Exception | None = None

    for attempt in range(max_attempts):
        try:
            resp = sess.get(url, params=params, timeout=timeout)
            if resp.status_code == 429:
                last_err = RuntimeError(f"HTTP 429 Too Many Requests for '{desc}'")
                retry_after = resp.headers.get("Retry-After")
                wait_s = (
                    float(retry_after)
                    if (retry_after and retry_after.isdigit())
                    else min(2.0 * (2**attempt), 30.0)
                )
                time.sleep(wait_s)
                continue
            if 500 <= resp.status_code < 600:
                last_err = RuntimeError(f"HTTP {resp.status_code} for '{desc}'")
                time.sleep(min(1.5 * (attempt + 1), 15.0))
                continue
            resp.raise_for_status()
            return resp
        except requests.HTTPError as exc:
            # Fail fast on non-429 4xx client errors (e.g. 404 Not Found)
            status = exc.response.status_code if exc.response is not None else None
            if status is not None and 400 <= status < 500 and status != 429:
                raise RuntimeError(f"HTTP {status} for '{desc}': {exc}") from exc
            last_err = exc
            time.sleep(min(1.5 * (attempt + 1), 15.0))
        except requests.RequestException as exc:
            last_err = exc
            time.sleep(min(1.5 * (attempt + 1), 15.0))

    raise RuntimeError(f"Failed to fetch '{desc}': {last_err}") from last_err


def wiki_cache_path(tier: str, league_id: str, start_year: int) -> Path:
    return WIKI_CACHE_DIR / f"{tier}_{league_id}_{format_season_ascii(start_year)}.json"


def fd_cache_path(league_id: str, start_year: int) -> Path:
    return FD_CACHE_DIR / f"t1_{league_id}_{format_season_ascii(start_year)}.csv"


def fetch_wiki_page(
    title: str,
    cache_path: Path,
    session: requests.Session | None = None,
    force: bool = False,
) -> dict:
    """Fetch rendered HTML for a Wikipedia season page, with disk caching."""
    if cache_path.exists() and not force:
        return json.loads(cache_path.read_text(encoding="utf-8"))

    params = {
        "action": "parse",
        "page": title,
        "redirects": "1",
        "prop": "text|displaytitle",
        "format": "json",
    }
    resp = _get_with_retry(
        WIKI_API_URL,
        params=params,
        session=session,
        max_attempts=8,
        label=title,
    )
    payload = resp.json()
    if "error" in payload:
        # Permanent MediaWiki API error (e.g. missingtitle) — fail fast without retrying
        raise RuntimeError(f"Wikipedia API error for '{title}': {payload['error']}")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.15)
    return payload


def fetch_fd_csv(
    league: LeagueConfig,
    start_year: int,
    session: requests.Session | None = None,
    force: bool = False,
) -> Path:
    """Fetch match-level CSV from football-data.co.uk for independent cross-validation."""
    cache_path = fd_cache_path(league.league_id, start_year)
    if cache_path.exists() and not force:
        return cache_path

    season_code = format_season_fd(start_year)
    url = f"https://www.football-data.co.uk/mmz4281/{season_code}/{league.football_data_t1_code}.csv"
    resp = _get_with_retry(url, session=session, max_attempts=4, label=url)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(resp.content)
    return cache_path


def resolve_wiki_redirects(
    titles: Iterable[str],
    cache_path: Path | None = None,
    force: bool = False,
) -> dict[str, dict]:
    """Resolve Wikipedia club article titles to canonical pageid + title via MediaWiki API."""
    cache_file = cache_path or (WIKI_CACHE_DIR / "_club_redirects.json")
    existing: dict[str, dict] = {}
    if cache_file.exists() and not force:
        existing = json.loads(cache_file.read_text(encoding="utf-8"))

    unique_titles = sorted({t.strip() for t in titles if t and t.strip()})
    missing = [t for t in unique_titles if t not in existing]
    if not missing:
        return existing

    sess = _make_session()
    for i in range(0, len(missing), 45):
        batch = missing[i : i + 45]
        params = {
            "action": "query",
            "titles": "|".join(batch),
            "redirects": "1",
            "format": "json",
        }
        resp = _get_with_retry(
            WIKI_API_URL,
            params=params,
            session=sess,
            max_attempts=6,
            label=f"redirects batch {i // 45 + 1}",
        )
        payload = resp.json()
        if "error" in payload:
            raise RuntimeError(f"Wikipedia redirect API error: {payload['error']}")
        data = payload["query"]

        norm_map = {n["from"]: n["to"] for n in data.get("normalized", [])}
        redir_map = {r["from"]: r["to"] for r in data.get("redirects", [])}
        pages_by_title = {}
        for page in data.get("pages", {}).values():
            pages_by_title[page["title"]] = {
                "pageid": page.get("pageid"),
                "canonical_title": page["title"],
                "missing": "missing" in page,
            }

        for raw_title in batch:
            cur = norm_map.get(raw_title, raw_title)
            seen = set()
            while cur in redir_map and cur not in seen:
                seen.add(cur)
                cur = redir_map[cur]
            info = pages_by_title.get(
                cur,
                {"pageid": None, "canonical_title": cur, "missing": True},
            )
            existing[raw_title] = info

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    return existing


def fetch_all_sources(force: bool = False, max_workers: int = 2) -> dict[str, int]:
    """Download and cache all Wikipedia season tables (including next-season rosters) and football-data CSVs."""
    wiki_jobs: list[tuple[str, str, int, str, Path]] = []
    for lg in LEAGUES:
        for y in T1_START_YEARS:
            title = lg.wiki_t1_title_fn(y)
            wiki_jobs.append(("t1", lg.league_id, y, title, wiki_cache_path("t1", lg.league_id, y)))
        roster_title = lg.wiki_t1_title_fn(NEXT_ROSTER_YEAR)
        wiki_jobs.append(
            (
                "t1_roster",
                lg.league_id,
                NEXT_ROSTER_YEAR,
                roster_title,
                wiki_cache_path("t1_roster", lg.league_id, NEXT_ROSTER_YEAR),
            )
        )
        for y in T2_START_YEARS:
            title = lg.wiki_t2_title_fn(y)
            wiki_jobs.append(("t2", lg.league_id, y, title, wiki_cache_path("t2", lg.league_id, y)))

    fd_jobs: list[tuple[LeagueConfig, int]] = [
        (lg, y) for lg in LEAGUES for y in T1_START_YEARS
    ]

    wiki_fetched = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(fetch_wiki_page, title, path, None, force): (tier, lid, y, title)
            for tier, lid, y, title, path in wiki_jobs
        }
        for fut in as_completed(futures):
            fut.result()
            wiki_fetched += 1

    fd_fetched = 0
    with ThreadPoolExecutor(max_workers=max(max_workers, 4)) as pool:
        futures = {
            pool.submit(fetch_fd_csv, lg, y, None, force): (lg.league_id, y)
            for lg, y in fd_jobs
        }
        for fut in as_completed(futures):
            fut.result()
            fd_fetched += 1

    return {"wikipedia_pages": wiki_fetched, "football_data_csvs": fd_fetched}
