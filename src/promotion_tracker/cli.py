"""CLI entrypoint for the promotion-tracker data pipeline."""

from __future__ import annotations

import argparse
import json
import sys

from .fetcher import fetch_all_sources
from .pipeline import run_build


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="promotion-tracker",
        description="Fetch, build, validate, and summarize promoted-team survival datasets.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="Download and cache raw Wikipedia and football-data.co.uk sources.")
    p_fetch.add_argument("--force", action="store_true", help="Re-download even if cached.")
    p_fetch.add_argument("--workers", type=int, default=2, help="Max concurrent Wikipedia workers.")

    p_build = sub.add_parser("build", help="Parse cached sources, compute datasets, validate, and export CSV/JSON.")
    p_build.add_argument("--fetch-missing", action="store_true", help="Fetch missing raw files before building.")

    p_all = sub.add_parser("all", help="Run fetch + build + validation summary.")
    p_all.add_argument("--force", action="store_true", help="Re-download raw sources.")
    p_all.add_argument("--workers", type=int, default=2, help="Max concurrent Wikipedia workers.")

    args = parser.parse_args(argv)

    if args.command == "fetch":
        counts = fetch_all_sources(force=args.force, max_workers=args.workers)
        print(json.dumps(counts, indent=2))
        return 0

    if args.command == "all":
        counts = fetch_all_sources(force=args.force, max_workers=args.workers)
        print("Fetched:", json.dumps(counts))
        result = run_build(fetch_if_missing=False)
    else:
        result = run_build(fetch_if_missing=args.fetch_missing)

    val = result["validation"]
    print("Validation summary:", json.dumps(val["summary"], indent=2))
    if not val["passed"]:
        print("VALIDATION ERRORS:", json.dumps(val["errors"], indent=2), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
