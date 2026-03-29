"""
main.py — Entry point for the LinkedIn Job Agent pipeline.

TWO-STEP WORKFLOW:
  Step 1 — Find jobs:
    python search.py --preset flutter --remote --limit 30
    python search.py --keywords "python backend" --location "Pakistan"

  Step 2 — Process jobs (scrape + match + propose):
    python main.py --file jobs_20260328_120000.csv   # from search output
    python main.py --dry-run --file jobs.csv          # just scrape + score
    python main.py https://linkedin.com/jobs/view/123 # single URL

Options:
    --dry-run     Scrape and match only, no proposals or sending
    --headless    Run browser without visible window
    --file/-f     Text file (one URL per line) OR CSV from search.py
"""

import sys
import os
import csv
import argparse
import logging
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

os.makedirs("logs", exist_ok=True)
os.makedirs("memory", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f"logs/agent_{datetime.now().strftime('%Y%m%d')}.log")
    ]
)
logger = logging.getLogger(__name__)


def validate_env():
    login_mode = os.getenv("LOGIN_MODE", "google").lower()
    llm_provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    llm_keys = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY"]

    if login_mode == "email":
        missing = [k for k in ["LINKEDIN_EMAIL", "LINKEDIN_PASSWORD"] if not os.getenv(k)]
        if missing:
            print(f"\n❌ LOGIN_MODE=email requires: {', '.join(missing)} in .env\n")
            sys.exit(1)

    if llm_provider != "ollama":
        has_llm = any(os.getenv(k) for k in llm_keys)
        if not has_llm:
            print("\n❌ No LLM API key found. Set ANTHROPIC_API_KEY or OPENAI_API_KEY in .env")
            print("   Or switch to free local LLM: set LLM_PROVIDER=ollama in .env\n")
            sys.exit(1)

    print(f"✅ Environment validated. Login: {login_mode.upper()} | LLM: {llm_provider.upper()}")


def load_urls_from_file(filepath: str) -> list[str]:
    """
    Load URLs from either:
    - A plain text file (one URL per line)
    - A CSV file exported by search.py (reads 'url' column)
    """
    urls = []

    if filepath.endswith(".csv"):
        with open(filepath, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if "url" not in (reader.fieldnames or []):
                print(f"❌ CSV file has no 'url' column. Columns found: {reader.fieldnames}")
                sys.exit(1)
            for row in reader:
                if row.get("url", "").strip():
                    urls.append(row["url"].strip())
        print(f"📊 Loaded {len(urls)} URLs from CSV: {filepath}")
    else:
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    urls.append(line)
        print(f"📄 Loaded {len(urls)} URLs from: {filepath}")

    return urls


def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Job Agent — Scrape, match, and apply to jobs"
    )
    parser.add_argument("urls", nargs="*", help="LinkedIn job page URLs")
    parser.add_argument("--file", "-f", help="Text or CSV file with job URLs")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument(
        "--dry-run", action="store_true", default=False,
        help="Scrape + match only — no proposals or sending"
    )
    parser.add_argument(
        "--export-csv", "-o", default="",
        help="Export scrape results to CSV (e.g. --export-csv results.csv)"
    )

    args = parser.parse_args()

    # Collect URLs
    urls = list(args.urls)
    if args.file:
        if not os.path.exists(args.file):
            print(f"❌ File not found: {args.file}")
            sys.exit(1)
        urls.extend(load_urls_from_file(args.file))

    if not urls:
        print("\n❌ No URLs provided.")
        print("   Usage: python main.py https://linkedin.com/jobs/view/...")
        print("   Or:    python main.py --file jobs.csv")
        print("   Or:    python search.py --preset flutter  (to find jobs first)\n")
        sys.exit(1)

    # Deduplicate
    urls = list(dict.fromkeys(urls))
    print(f"\n🎯 Processing {len(urls)} job URL(s)...\n")

    validate_env()

    # Init memory
    from memory.job_tracker import init_db
    from memory.vector_store import init_skills_collection
    init_db()
    init_skills_collection()
    print("✅ Database and vector store ready.\n")

    # Fetch pages
    print(f"🌐 Launching browser (headless={args.headless})...")
    print("   LinkedIn login in progress...\n")

    from agents.browser_agent import get_job_pages_sync
    page_data_list = get_job_pages_sync(urls, headless=args.headless)

    successful = [p for p in page_data_list if p.get("html")]
    failed     = [p for p in page_data_list if not p.get("html")]

    if failed:
        print(f"⚠️  {len(failed)} URL(s) failed to load:")
        for f in failed:
            print(f"   ✗ {f['url']} — {f.get('error', 'Unknown error')}")

    if not successful:
        print("\n❌ No pages loaded. Check LinkedIn login.")
        sys.exit(1)

    print(f"✅ {len(successful)} page(s) loaded.\n")

    # ── Dry run: scrape + match + optional CSV export ──────────────────────────
    if args.dry_run:
        from agents.scraper import parse_job
        from agents.matcher import match_job
        import csv as csv_module

        print("🔍 DRY RUN — Scraping and matching only\n")
        results = []

        for page in successful:
            job = parse_job(page)
            match = match_job(job)
            results.append({**job, **match})

            score = match["match_score"]
            rec = match["recommendation"].upper()
            icon = "✅" if rec == "APPLY" else "⏭️"
            print(f"  {icon} [{score:3d}%] {job['title']} at {job['company']}")
            print(f"         {rec} — {match.get('reason','')}")
            if match.get("matched_skills"):
                print(f"         Matched: {', '.join(match['matched_skills'])}")
            print()

        # Export to CSV if requested
        csv_out = args.export_csv or f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        if results:
            fields = [
                "title", "company", "location", "url", "salary", "job_type",
                "easy_apply", "match_score", "recommendation", "reason",
                "matched_skills", "missing_skills", "posted_date"
            ]
            with open(csv_out, "w", newline="", encoding="utf-8") as f:
                writer = csv_module.DictWriter(f, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(results)
            print(f"📊 Results saved to: {csv_out}")
        return

    # ── Full pipeline ──────────────────────────────────────────────────────────
    from agents.orchestrator import run_pipeline
    results = run_pipeline(page_data_list)

    # Summary
    applied  = [r for r in results if r.get("action") == "apply"]
    skipped  = [r for r in results if r.get("action") == "skip"]
    errors   = [r for r in results if r.get("action") == "error"]

    print("\n" + "═" * 55)
    print("  AGENT RUN COMPLETE")
    print("═" * 55)
    print(f"  Processed : {len(results)}")
    print(f"  Applied   : {len(applied)}")
    print(f"  Skipped   : {len(skipped)}")
    print(f"  Errors    : {len(errors)}")
    print(f"\n  Dashboard : streamlit run dashboard/app.py")
    print("═" * 55 + "\n")


if __name__ == "__main__":
    main()