"""Canonical club identity resolution across seasons and tiers."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .parser import RawStandingRow


@dataclass(frozen=True)
class ClubIdentity:
    club_id: str
    club_name: str
    wiki_canonical_title: str
    wiki_pageid: int | None


# Explicit canonical title overrides for any Wikipedia article edge cases
# (e.g. clubs whose Wikipedia title changed, or merged/renamed clubs).
# Populated if audit reveals any split identities.
CANONICAL_TITLE_OVERRIDES: dict[str, str] = {}

# Clean display name overrides where Wikipedia's article title has verbose suffixes
# that are awkward in tables/charts; otherwise we derive clean names from the most
# frequent/latest table display name for that club_id.
DISPLAY_NAME_OVERRIDES: dict[str, str] = {}


def slugify_club(text: str) -> str:
    """Create a deterministic, ASCII lowercase snake_case club slug."""
    norm = unicodedata.normalize("NFKD", text)
    ascii_txt = norm.encode("ascii", "ignore").decode("ascii")
    ascii_txt = ascii_txt.lower()
    # Strip common trailing club suffixes in Wikipedia article titles only if desired,
    # actually keep canonical title readable & collision-free by normalizing punctuation.
    ascii_txt = re.sub(r"[^a-z0-9]+", "_", ascii_txt).strip("_")
    return ascii_txt


def _clean_wiki_title_for_slug(canonical_title: str) -> str:
    """Strip parenthetical disambiguators like '(football club)' while keeping uniqueness."""
    # Keep distinct club names intact (e.g. 'Real Sociedad B' stays distinct from 'Real Sociedad').
    cleaned = re.sub(r"\s*\((?:football|soccer|sports?)[^)]*\)$", "", canonical_title, flags=re.I)
    return cleaned.strip()


def build_club_registry(
    rows: list[RawStandingRow],
    redirect_map: dict[str, dict],
) -> tuple[dict[tuple[str, str | None, str], ClubIdentity], dict[str, ClubIdentity]]:
    """
    Build a mapping from (league_id, wiki_club_title, team_display) -> ClubIdentity.

    Using Wikipedia's resolved canonical article title (via MediaWiki redirects API)
    guarantees that club name variations like 'Wolves' vs 'Wolverhampton Wanderers'
    or '1. FC Köln' vs 'FC Köln' resolve to the exact same club_id across 21 seasons.
    """
    # Step 1: Resolve every row to a canonical Wikipedia key (or fallback to league+display)
    key_to_meta: dict[str, dict] = {}
    key_display_counts: dict[str, dict[str, tuple[int, int]]] = {}  # key -> {display: (latest_year, count)}

    def _canonical_key(row: RawStandingRow) -> tuple[str, str, int | None]:
        if row.wiki_club_title:
            info = redirect_map.get(row.wiki_club_title)
            canonical_title = (
                info["canonical_title"]
                if info and info.get("canonical_title")
                else row.wiki_club_title
            )
            canonical_title = CANONICAL_TITLE_OVERRIDES.get(canonical_title, canonical_title)
            pageid = info.get("pageid") if info else None
            return f"wiki::{canonical_title}", canonical_title, pageid
        fallback = f"{row.league_id}::{row.team_display}"
        return f"raw::{fallback}", row.team_display, None

    row_keys: list[tuple[tuple[str, str | None, str], str]] = []
    for row in rows:
        ckey, canonical_title, pageid = _canonical_key(row)
        if ckey not in key_to_meta:
            key_to_meta[ckey] = {
                "canonical_title": canonical_title,
                "pageid": pageid,
                "league_ids": set(),
            }
        key_to_meta[ckey]["league_ids"].add(row.league_id)

        disp_map = key_display_counts.setdefault(ckey, {})
        prev_year, prev_cnt = disp_map.get(row.team_display, (0, 0))
        disp_map[row.team_display] = (max(prev_year, row.start_year), prev_cnt + 1)
        row_keys.append(((row.league_id, row.wiki_club_title, row.team_display), ckey))

    # Step 2: Assign unique slugs and clean display names
    used_slugs: dict[str, str] = {}
    identities_by_key: dict[str, ClubIdentity] = {}
    identities_by_id: dict[str, ClubIdentity] = {}

    for ckey, meta in sorted(key_to_meta.items()):
        canonical_title = meta["canonical_title"]
        slug_base = slugify_club(_clean_wiki_title_for_slug(canonical_title))
        slug = slug_base
        if slug in used_slugs and used_slugs[slug] != ckey:
            # Disambiguate rare slug collision using full canonical title
            slug = slugify_club(canonical_title)
        if slug in used_slugs and used_slugs[slug] != ckey:
            slug = f"{slug}_{meta['pageid'] or len(used_slugs)}"
        used_slugs[slug] = ckey

        # Choose the most recent (tie-broken by most frequent) Wikipedia table display name
        disp_candidates = key_display_counts[ckey]
        best_display = max(
            disp_candidates.items(),
            key=lambda kv: (kv[1][0], kv[1][1], -len(kv[0])),
        )[0]
        club_name = DISPLAY_NAME_OVERRIDES.get(slug, best_display)

        ident = ClubIdentity(
            club_id=slug,
            club_name=club_name,
            wiki_canonical_title=canonical_title,
            wiki_pageid=meta["pageid"],
        )
        identities_by_key[ckey] = ident
        identities_by_id[slug] = ident

    lookup: dict[tuple[str, str | None, str], ClubIdentity] = {}
    for triple, ckey in row_keys:
        lookup[triple] = identities_by_key[ckey]

    return lookup, identities_by_id
