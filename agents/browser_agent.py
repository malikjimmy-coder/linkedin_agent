"""
agents/browser_agent.py — Playwright LinkedIn browser with persistent session.

LOGIN HAPPENS ONCE — session is saved to SESSION_DIR and reused every run.
No more Google login popup on every run after the first time.

Login modes (LOGIN_MODE in .env):
  google  → Opens browser, you click Google once, session saved forever
  email   → Email + password from .env
"""

import os
import asyncio
import logging
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

logger = logging.getLogger(__name__)

LOGIN_MODE  = os.getenv("LOGIN_MODE", "google").lower()
SESSION_DIR = os.getenv("SESSION_DIR", "/tmp/linkedin-agent-session")
SESSION_FILE = os.path.join(SESSION_DIR, "linkedin_session.json")


class LinkedInBrowser:
    def __init__(self, headless: bool = False):
        self.headless = headless
        self._browser: Browser = None
        self._context: BrowserContext = None
        self._page: Page = None
        self._playwright = None

    async def start(self):
        self._playwright = await async_playwright().start()
        os.makedirs(SESSION_DIR, exist_ok=True)

        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
        )

        # Load saved session if it exists — skips login entirely
        ctx_kwargs = {
            "user_agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "viewport": {"width": 1280, "height": 800}
        }
        if os.path.exists(SESSION_FILE):
            ctx_kwargs["storage_state"] = SESSION_FILE
            logger.info(f"Loading saved session from {SESSION_FILE}")

        self._context = await self._browser.new_context(**ctx_kwargs)
        self._page = await self._context.new_page()

        # Check if session is still valid
        if await self._is_logged_in():
            logger.info("✅ Session valid — skipping login.")
        else:
            logger.info("Session expired or missing — logging in...")
            await self._do_login()
            # Save session for next run
            await self._context.storage_state(path=SESSION_FILE)
            logger.info(f"✅ Session saved to {SESSION_FILE} — next run skips login.")

    async def _is_logged_in(self) -> bool:
        """Quick check: navigate to feed and see if we're logged in."""
        try:
            await self._page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=15000
            )
            url = self._page.url
            return "feed" in url and "login" not in url and "authwall" not in url
        except Exception:
            return False

    async def _do_login(self):
        if LOGIN_MODE == "google":
            await self._login_google()
        else:
            await self._login_email()

    async def _login_google(self):
        await self._page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        await self._page.wait_for_timeout(2000)

        # Try multiple selectors for Google button
        for sel in [
            "a[data-tracking-control-name*='google']",
            "a[href*='google']",
            "a:has-text('Google')",
            ".google-auth-button",
        ]:
            try:
                btn = await self._page.query_selector(sel)
                if btn:
                    await btn.click()
                    logger.info("Clicked Google sign-in button.")
                    break
            except Exception:
                continue

        print("\n" + "─" * 58)
        print("  ACTION REQUIRED (one-time only):")
        print("  Complete Google login in the browser window.")
        print("  After this, session is saved — you won't see this again.")
        print("─" * 58 + "\n")

        await self._page.wait_for_url("**/feed/**", timeout=120000)
        logger.info("Google login completed.")

    async def _login_email(self):
        email    = os.getenv("LINKEDIN_EMAIL", "")
        password = os.getenv("LINKEDIN_PASSWORD", "")
        if not email or not password:
            raise ValueError("Set LINKEDIN_EMAIL and LINKEDIN_PASSWORD in .env")

        await self._page.goto("https://www.linkedin.com/login", wait_until="networkidle")
        await self._page.fill("#username", email)
        await self._page.fill("#password", password)
        await self._page.click("button[type='submit']")

        try:
            await self._page.wait_for_url("**/feed/**", timeout=20000)
        except Exception:
            await self._page.screenshot(path="logs/login_failed.png")
            raise RuntimeError("Email login failed. Check logs/login_failed.png")

    async def get_job_page(self, url: str) -> dict:
        logger.info(f"Fetching: {url}")
        await self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await self._page.wait_for_timeout(1500)

        # Expand "Show more" in job description
        for sel in [
            "button.jobs-description__footer-button",
            "button[aria-label*='more']",
            "button:has-text('Show more')",
        ]:
            try:
                btn = await self._page.query_selector(sel)
                if btn:
                    await btn.click()
                    await self._page.wait_for_timeout(500)
                    break
            except Exception:
                pass

        html = await self._page.content()
        return {"url": url, "html": html, "page_title": await self._page.title()}

    async def close(self):
        # Save session before closing
        try:
            if self._context:
                await self._context.storage_state(path=SESSION_FILE)
        except Exception:
            pass
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()


def get_job_pages_sync(urls: list, headless: bool = False) -> list:
    async def _run():
        browser = LinkedInBrowser(headless=headless)
        await browser.start()
        results = []
        for url in urls:
            try:
                data = await browser.get_job_page(url)
                results.append(data)
            except Exception as e:
                logger.error(f"Failed: {url} — {e}")
                results.append({"url": url, "html": "", "page_title": "", "error": str(e)})
        await browser.close()
        return results

    return asyncio.run(_run())