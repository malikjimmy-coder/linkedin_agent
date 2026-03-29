"""
agents/scraper.py — LinkedIn job page scraper.
Handles modern LinkedIn HTML which uses JSON-LD and dynamic class names.
Falls back through multiple strategies to extract job data reliably.
"""

import re
import json
import logging
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


def parse_job(page_data: dict) -> dict:
    """
    Parse raw LinkedIn job page HTML into a clean structured dict.
    Uses JSON-LD first (most reliable), then HTML selectors as fallback.
    """
    html = page_data.get("html", "")
    url  = page_data.get("url", "")

    if not html:
        logger.warning(f"Empty HTML for: {url}")
        return _empty_job(url)

    soup = BeautifulSoup(html, "html.parser")

    # ── Strategy 1: JSON-LD structured data (LinkedIn embeds this) ─────────
    job = _parse_json_ld(soup, url)
    if job and job.get("title") and job["title"] != "Unknown Title":
        logger.info(f"Parsed via JSON-LD: '{job['title']}' at '{job['company']}'")
        return job

    # ── Strategy 2: HTML selectors ─────────────────────────────────────────
    job = _parse_html(soup, url)
    logger.info(f"Parsed via HTML: '{job['title']}' at '{job['company']}'")
    return job


# ── JSON-LD Parser ─────────────────────────────────────────────────────────────

def _parse_json_ld(soup: BeautifulSoup, url: str) -> dict | None:
    """
    LinkedIn embeds JobPosting schema as JSON-LD in <script> tags.
    This is the most stable way to extract data — unaffected by CSS changes.
    """
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                data = next((d for d in data if d.get("@type") == "JobPosting"), None)
            if not data or data.get("@type") != "JobPosting":
                continue

            company = ""
            if isinstance(data.get("hiringOrganization"), dict):
                company = data["hiringOrganization"].get("name", "")
            elif isinstance(data.get("hiringOrganization"), str):
                company = data["hiringOrganization"]

            location = ""
            if isinstance(data.get("jobLocation"), dict):
                addr = data["jobLocation"].get("address", {})
                parts = [addr.get("addressLocality",""), addr.get("addressRegion",""), addr.get("addressCountry","")]
                location = ", ".join(p for p in parts if p)
            elif isinstance(data.get("jobLocation"), list) and data["jobLocation"]:
                loc = data["jobLocation"][0]
                if isinstance(loc, dict):
                    addr = loc.get("address", {})
                    parts = [addr.get("addressLocality",""), addr.get("addressRegion",""), addr.get("addressCountry","")]
                    location = ", ".join(p for p in parts if p)

            description = data.get("description", "")
            # Strip HTML tags from description
            description = BeautifulSoup(description, "html.parser").get_text(separator="\n", strip=True)

            return {
                "url": url,
                "title": data.get("title", "Unknown Title"),
                "company": company or "Unknown Company",
                "location": location or data.get("jobLocationType", "Not specified"),
                "workplace_type": data.get("jobLocationType", "Not specified"),
                "description": description[:8000],
                "requirements": [],
                "salary": _extract_salary_from_text(description),
                "job_type": data.get("employmentType", "Not specified"),
                "applicant_count": "Unknown",
                "posted_date": data.get("datePosted", "Unknown"),
                "easy_apply": _has_easy_apply(soup),
            }
        except Exception as e:
            logger.debug(f"JSON-LD parse error: {e}")
            continue

    return None


# ── HTML Fallback Parser ───────────────────────────────────────────────────────

def _parse_html(soup: BeautifulSoup, url: str) -> dict:
    """Fallback: extract from HTML using multiple selector strategies."""
    return {
        "url": url,
        "title": _extract_title(soup),
        "company": _extract_company(soup),
        "location": _extract_location(soup),
        "workplace_type": _extract_workplace_type(soup),
        "description": _extract_description(soup),
        "requirements": [],
        "salary": _extract_salary(soup),
        "job_type": _extract_job_type(soup),
        "applicant_count": _extract_applicant_count(soup),
        "posted_date": _extract_posted_date(soup),
        "easy_apply": _has_easy_apply(soup),
    }


def _extract_title(soup: BeautifulSoup) -> str:
    # Try meta tags first — very reliable
    meta = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "title"})
    if meta and meta.get("content"):
        title = meta["content"]
        # LinkedIn og:title is often "Job Title at Company | LinkedIn" — strip suffix
        title = re.sub(r'\s*\|\s*LinkedIn\s*$', '', title).strip()
        if " at " in title:
            title = title.split(" at ")[0].strip()
        if title:
            return title

    selectors = [
        "h1.top-card-layout__title",
        "h1.jobs-unified-top-card__job-title",
        "h1[class*='job-title']",
        "h1[class*='title']",
        ".job-details-jobs-unified-top-card__job-title h1",
        "h1",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(strip=True)
            if text and len(text) < 200:
                return text
    return "Unknown Title"


def _extract_company(soup: BeautifulSoup) -> str:
    # Try meta description
    meta = soup.find("meta", property="og:description")
    if meta and meta.get("content"):
        m = re.search(r'at ([^.]+)\.', meta["content"])
        if m:
            return m.group(1).strip()

    selectors = [
        "a.topcard__org-name-link",
        "a.jobs-unified-top-card__company-name",
        ".job-details-jobs-unified-top-card__company-name a",
        "[class*='company-name']",
        ".topcard__flavor a",
        "a[data-tracking-control-name*='company']",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(strip=True)
            if text:
                return text
    return "Unknown Company"


def _extract_location(soup: BeautifulSoup) -> str:
    selectors = [
        ".topcard__flavor--bullet",
        ".jobs-unified-top-card__bullet",
        ".job-details-jobs-unified-top-card__primary-description-without-tagline span",
        "[class*='location']",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(strip=True)
            if text and len(text) < 100:
                return text
    return "Unknown Location"


def _extract_workplace_type(soup: BeautifulSoup) -> str:
    text = soup.get_text().lower()
    for kw in ["remote", "hybrid", "on-site", "onsite", "in-person"]:
        if kw in text:
            return kw.replace("-", " ").title()
    return "Not specified"


def _extract_description(soup: BeautifulSoup) -> str:
    selectors = [
        "div.jobs-description__content",
        "div.description__text",
        "div#job-details",
        "section.description",
        "[class*='job-description']",
        "[class*='description__text']",
    ]
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(separator="\n", strip=True)
            text = re.sub(r'\n{3,}', '\n\n', text)
            if len(text) > 100:
                return text[:8000]

    # Last resort: grab body text
    body = soup.find("body")
    return body.get_text(separator="\n", strip=True)[:8000] if body else ""


def _extract_salary(soup: BeautifulSoup) -> str:
    return _extract_salary_from_text(soup.get_text())


def _extract_salary_from_text(text: str) -> str:
    pattern = re.compile(
        r'(\$[\d,]+(?:\s*[-–]\s*\$[\d,]+)?(?:\s*/\s*(?:yr|year|month|hr|hour|annum))?)',
        re.IGNORECASE
    )
    match = pattern.search(text)
    return match.group(0).strip() if match else "Not mentioned"


def _extract_job_type(soup: BeautifulSoup) -> str:
    text = soup.get_text()
    for jt in ["Full-time", "Part-time", "Contract", "Freelance", "Internship", "Temporary"]:
        if jt.lower() in text.lower():
            return jt
    return "Not specified"


def _extract_applicant_count(soup: BeautifulSoup) -> str:
    pattern = re.compile(r'(\d[\d,]*)\s+applicants?', re.IGNORECASE)
    match = pattern.search(soup.get_text())
    return match.group(0) if match else "Unknown"


def _extract_posted_date(soup: BeautifulSoup) -> str:
    el = soup.select_one("span.posted-time-ago__text, .jobs-unified-top-card__posted-date, time")
    return el.get_text(strip=True) if el else "Unknown"


def _has_easy_apply(soup: BeautifulSoup) -> bool:
    btn = soup.select_one("button.jobs-apply-button")
    if btn and "easy apply" in btn.get_text().lower():
        return True
    return "easy apply" in soup.get_text().lower()


def _empty_job(url: str) -> dict:
    return {
        "url": url, "title": "Parse Failed", "company": "",
        "location": "", "workplace_type": "", "description": "",
        "requirements": [], "salary": "", "job_type": "",
        "applicant_count": "", "posted_date": "", "easy_apply": False
    }