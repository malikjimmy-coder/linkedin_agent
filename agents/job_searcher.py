"""
agents/job_searcher.py — LinkedIn job search with persistent session.
Reads search preferences from config.py — no hardcoding needed.
Also cleans up duplicate text in titles that LinkedIn duplicates in search results.
"""

import asyncio
import csv
import logging
import os
import re
from datetime import datetime
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

SESSION_DIR  = os.getenv("SESSION_DIR", "/tmp/linkedin-agent-session")
SESSION_FILE = os.path.join(SESSION_DIR, "linkedin_session.json")
LOGIN_MODE   = os.getenv("LOGIN_MODE", "google").lower()

# Preset keyword groups (used by --preset flag)
SEARCH_PRESETS = {
    "flutter":  ["Flutter developer", "Flutter Android developer", "Flutter iOS developer"],
    "android":  ["Android developer", "Android Kotlin developer", "Jetpack Compose developer"],
    "python":   ["Python backend developer", "FastAPI developer", "Django developer"],
    "mobile":   ["mobile app developer Flutter", "cross platform mobile developer"],
}


class LinkedInJobSearcher:
    def __init__(self):
        self._page = None
        self._browser = None
        self._playwright = None
        self._context = None

    async def start(self):
        self._playwright = await async_playwright().start()
        os.makedirs(SESSION_DIR, exist_ok=True)

        self._browser = await self._playwright.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
        )

        ctx_kwargs = {
            "user_agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        }
        if os.path.exists(SESSION_FILE):
            ctx_kwargs["storage_state"] = SESSION_FILE
            logger.info("Loading saved session...")

        self._context = await self._browser.new_context(**ctx_kwargs)
        self._page = await self._context.new_page()

        if await self._is_logged_in():
            logger.info("✅ Session valid — skipping login.")
        else:
            await self._do_login()
            await self._context.storage_state(path=SESSION_FILE)
            logger.info(f"✅ Session saved — next run skips login.")

    async def _is_logged_in(self) -> bool:
        try:
            await self._page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=15000)
            return "feed" in self._page.url and "login" not in self._page.url
        except Exception:
            return False

    async def _do_login(self):
        await self._page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        await self._page.wait_for_timeout(2000)

        for sel in ["a[data-tracking-control-name*='google']", "a[href*='google']", "a:has-text('Google')"]:
            try:
                btn = await self._page.query_selector(sel)
                if btn:
                    await btn.click()
                    break
            except Exception:
                continue

        print("\n" + "─" * 58)
        print("  ACTION REQUIRED (one-time only):")
        print("  Complete Google login in the browser window.")
        print("  Session saved after — won't ask again.")
        print("─" * 58 + "\n")

        await self._page.wait_for_url("**/feed/**", timeout=120000)

    async def search_jobs(
            self,
            keywords: str,
            location: str = "",
            date_posted: str = "past_week",
            job_type: str = "",
            remote: bool = False,
            limit: int = 25
    ) -> list[dict]:
        jobs = []
        start = 0

        date_map = {"past_24h": "r86400", "past_week": "r604800", "past_month": "r2592000", "any": ""}
        date_filter = date_map.get(date_posted, "r604800")

        while len(jobs) < limit:
            url = self._build_url(keywords, location, date_filter, job_type, remote, start)
            await self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await self._page.wait_for_timeout(2000)
            await self._scroll_page()

            html = await self._page.content()
            page_jobs = self._parse_results(html)

            if not page_jobs:
                break

            jobs.extend(page_jobs)
            if len(page_jobs) < 25:
                break
            start += 25
            await asyncio.sleep(1.5)

        return jobs[:limit]

    def _build_url(self, keywords, location, date_filter, job_type, remote, start) -> str:
        import urllib.parse
        params = {"keywords": keywords, "start": start, "sortBy": "DD"}
        if location:
            params["location"] = location
        if date_filter:
            params["f_TPR"] = date_filter
        if job_type:
            params["f_JT"] = {"full_time": "F", "part_time": "P", "contract": "C", "internship": "I"}.get(job_type, "")
        if remote:
            params["f_WT"] = "2"
        return f"https://www.linkedin.com/jobs/search/?{urllib.parse.urlencode({k:v for k,v in params.items() if v})}"

    def _parse_results(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "html.parser")
        jobs = []
        seen_urls = set()

        # Try multiple card selectors
        cards = []
        for sel in [
            "li.jobs-search-results__list-item",
            "li[class*='job-result']",
            "div[class*='job-card-container']",
        ]:
            cards = soup.select(sel)
            if cards:
                break

        if not cards:
            # Fallback: extract all job view links
            for a in soup.find_all("a", href=re.compile(r'/jobs/view/\d+')):
                href = a.get("href", "")
                m = re.search(r'/jobs/view/(\d+)', href)
                if not m:
                    continue
                url = f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                jobs.append({
                    "title": _clean_title(a.get_text(strip=True)),
                    "company": "Unknown",
                    "location": "",
                    "url": url,
                    "posted_date": "",
                    "easy_apply": False,
                    "scraped_at": datetime.now().isoformat()
                })
            return jobs

        for card in cards:
            try:
                link = card.select_one("a[href*='/jobs/view/']")
                if not link:
                    continue
                m = re.search(r'/jobs/view/(\d+)', link.get("href", ""))
                if not m:
                    continue
                url = f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
                if url in seen_urls:
                    continue
                seen_urls.add(url)

                title_el = card.select_one(
                    ".job-card-list__title, .job-card-container__link, [class*='job-title'], a[class*='title']"
                )
                title = _clean_title(title_el.get_text(strip=True) if title_el else link.get_text(strip=True))

                company_el = card.select_one(
                    ".job-card-container__company-name, .artdeco-entity-lockup__subtitle, [class*='company-name']"
                )
                company = company_el.get_text(strip=True) if company_el else "Unknown"

                location_el = card.select_one(
                    ".job-card-container__metadata-item, [class*='location'], [class*='metadata']"
                )
                location = location_el.get_text(strip=True) if location_el else ""

                date_el = card.select_one("time, [class*='posted'], [class*='listdate']")
                posted = _clean_date(date_el.get_text(strip=True) if date_el else "")

                easy_apply = bool(card.select_one("[class*='easy-apply'], .job-card-container__apply-method"))

                jobs.append({
                    "title": title,
                    "company": company,
                    "location": location,
                    "url": url,
                    "posted_date": posted,
                    "easy_apply": easy_apply,
                    "scraped_at": datetime.now().isoformat()
                })
            except Exception as e:
                logger.debug(f"Card parse error: {e}")

        return jobs

    async def _scroll_page(self, scrolls: int = 6):
        for _ in range(scrolls):
            await self._page.evaluate("window.scrollBy(0, 800)")
            await asyncio.sleep(0.4)

    async def close(self):
        try:
            if self._context:
                await self._context.storage_state(path=SESSION_FILE)
        except Exception:
            pass
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()


# ── Helpers ────────────────────────────────────────────────────────────────────

def _clean_title(text: str) -> str:
    """Fix LinkedIn's double-title bug: 'Flutter DeveloperFlutter Developer' → 'Flutter Developer'"""
    if not text:
        return text
    # LinkedIn duplicates text in search cards
    half = len(text) // 2
    if len(text) > 10 and text[:half] == text[half:]:
        return text[:half]
    # Also handle " with verification" suffix
    text = re.sub(r'\s*with verification\s*$', '', text, flags=re.IGNORECASE)
    return text.strip()


def _clean_date(text: str) -> str:
    """'13 minutes agoWithin the past 24 hours' → '13 minutes ago'"""
    if not text:
        return text
    for suffix in ["Within the past 24 hours", "Within the past week", "Within the past month"]:
        text = text.replace(suffix, "").strip()
    return text


def export_to_csv(jobs: list[dict], filepath: str):
    if not jobs:
        return
    fieldnames = ["title", "company", "location", "url", "posted_date", "easy_apply", "scraped_at"]
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(jobs)
    print(f"\n✅ Saved {len(jobs)} jobs → {filepath}")


def search_jobs_sync(keywords, location="", date_posted="past_week",
                     job_type="", remote=False, limit=25) -> list[dict]:
    async def _run():
        s = LinkedInJobSearcher()
        await s.start()
        jobs = await s.search_jobs(keywords, location, date_posted, job_type, remote, limit)
        await s.close()
        return jobs
    return asyncio.run(_run())