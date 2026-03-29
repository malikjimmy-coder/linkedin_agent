"""
search.py — Find relevant jobs and export to CSV.
All search preferences come from config.py — edit that file to change keywords/locations.

Usage:
    python search.py                          # Use config.py preferences (recommended)
    python search.py --keywords "flutter"     # Override keywords
    python search.py --location "Pakistan"    # Override location
    python search.py --remote                 # Remote only
    python search.py --preset flutter         # Use a preset
    python search.py --limit 50              # More results
    python search.py --csv my_jobs.csv       # Custom output file
"""

import argparse
import logging
import os
import sys
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f"logs/search_{datetime.now().strftime('%Y%m%d')}.log")
    ]
)

def main():
    from config import (
        SEARCH_KEYWORDS, LOCAL_LOCATIONS, INCLUDE_REMOTE_GLOBAL,
        REMOTE_COUNTRIES, PREFERRED_JOB_TYPE, DATE_POSTED, JOBS_PER_SEARCH
    )
    from agents.job_searcher import SEARCH_PRESETS, search_jobs_sync, export_to_csv

    parser = argparse.ArgumentParser(description="LinkedIn Job Searcher")
    parser.add_argument("--keywords", "-k", action="append", default=[], help="Override search keywords")
    parser.add_argument("--preset", "-p", choices=list(SEARCH_PRESETS.keys()), help="Keyword preset")
    parser.add_argument("--location", "-l", default="", help="Override location")
    parser.add_argument("--remote", "-r", action="store_true", help="Remote jobs only")
    parser.add_argument("--date-posted", "-d", default="", help="past_24h | past_week | past_month")
    parser.add_argument("--job-type", "-t", default="", help="full_time | contract | part_time")
    parser.add_argument("--limit", "-n", type=int, default=0, help="Max jobs per search")
    parser.add_argument("--csv", "-o", default="", help="Output filename")
    args = parser.parse_args()

    # ── Build search plan from config + overrides ───────────────────────────
    keywords = args.keywords or (SEARCH_PRESETS[args.preset] if args.preset else SEARCH_KEYWORDS)
    date_posted = args.date_posted or DATE_POSTED
    job_type = args.job_type or PREFERRED_JOB_TYPE
    limit = args.limit or JOBS_PER_SEARCH

    # Build location list
    searches = []  # List of (keyword, location, remote) tuples

    if args.location:
        # Manual override — just use that location
        for kw in keywords:
            searches.append((kw, args.location, args.remote))
    else:
        # Local locations from config
        for kw in keywords:
            for loc in LOCAL_LOCATIONS:
                searches.append((kw, loc, False))
            # Global remote
            if INCLUDE_REMOTE_GLOBAL or args.remote:
                if REMOTE_COUNTRIES:
                    for country in REMOTE_COUNTRIES:
                        searches.append((kw, country, True))
                else:
                    searches.append((kw, "", True))  # Empty location = worldwide

    # Deduplicate searches
    searches = list(dict.fromkeys(searches))

    print(f"\n🔍 LinkedIn Job Search")
    print(f"   Keywords  : {len(keywords)} terms")
    print(f"   Searches  : {len(searches)} (keywords × locations)")
    print(f"   Date      : {date_posted}")
    print(f"   Job type  : {job_type or 'any'}")
    print(f"   Limit     : {limit} per search\n")

    all_jobs = []
    seen_urls = set()

    for i, (keyword, location, remote) in enumerate(searches, 1):
        loc_label = f"{location}" if location else "Worldwide"
        remote_label = " (Remote)" if remote else ""
        print(f"[{i}/{len(searches)}] '{keyword}' in {loc_label}{remote_label}")

        try:
            jobs = search_jobs_sync(
                keywords=keyword,
                location=location,
                date_posted=date_posted,
                job_type=job_type,
                remote=remote,
                limit=limit
            )
            new_jobs = [j for j in jobs if j["url"] not in seen_urls]
            seen_urls.update(j["url"] for j in new_jobs)
            all_jobs.extend(new_jobs)
            print(f"   → {len(jobs)} found, {len(new_jobs)} new. Total: {len(all_jobs)}")
        except Exception as e:
            print(f"   ✗ Failed: {e}")

    if not all_jobs:
        print("\n❌ No jobs found.")
        sys.exit(1)

    csv_path = args.csv or f"jobs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    export_to_csv(all_jobs, csv_path)

    print(f"\n{'═'*55}")
    print(f"  DONE: {len(all_jobs)} jobs saved to {csv_path}")
    print(f"\n  Next — process and match jobs:")
    print(f"  python main.py --dry-run --file {csv_path}")
    print(f"{'═'*55}\n")

if __name__ == "__main__":
    main()