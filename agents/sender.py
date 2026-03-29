"""
agents/sender.py — Sends job applications via email or LinkedIn Easy Apply.
Supports Gmail SMTP and Playwright-based Easy Apply form filling.
"""

import os
import smtplib
import asyncio
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

logger = logging.getLogger(__name__)


def send_email(to_address: str, subject: str, body: str) -> bool:
    """
    Send an email using Gmail SMTP (App Password required).
    Returns True on success, False on failure.
    """
    from_email = os.getenv("EMAIL_FROM")
    app_password = os.getenv("EMAIL_APP_PASSWORD")

    if not from_email or not app_password:
        logger.error("EMAIL_FROM and EMAIL_APP_PASSWORD must be set in .env")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = from_email
        msg["To"] = to_address

        # Plain text version
        part = MIMEText(body, "plain")
        msg.attach(part)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(from_email, app_password)
            server.sendmail(from_email, to_address, msg.as_string())

        logger.info(f"Email sent to {to_address} — Subject: {subject}")
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error(
            "Gmail authentication failed. "
            "Make sure you're using an App Password, not your regular password. "
            "Enable 2FA and generate one at: "
            "Google Account → Security → App passwords"
        )
        return False
    except Exception as e:
        logger.error(f"Email send failed: {e}")
        return False


def attempt_easy_apply(job_url: str, cover_letter: str) -> bool:
    """
    Attempt LinkedIn Easy Apply for a job URL.
    Uses Playwright to click Easy Apply and fill in any text fields.
    Returns True if application was submitted.
    """
    async def _run():
        from agents.browser_agent import LinkedInBrowser
        browser = LinkedInBrowser(headless=False)  # Visible so you can monitor
        try:
            await browser.start()
            page = browser._page

            await page.goto(job_url, wait_until="networkidle", timeout=30000)

            # Click Easy Apply button
            try:
                btn = await page.wait_for_selector(
                    "button.jobs-apply-button", timeout=5000
                )
                await btn.click()
                await page.wait_for_timeout(2000)
            except Exception:
                logger.warning("Easy Apply button not found on page.")
                return False

            # Fill cover letter / additional info if field present
            try:
                textarea = await page.query_selector(
                    "textarea[name*='coverLetter'], textarea[id*='cover']"
                )
                if textarea:
                    await textarea.fill(cover_letter[:2000])
                    logger.info("Filled cover letter field.")
            except Exception:
                pass

            # Take screenshot before submitting
            await page.screenshot(path=f"logs/easy_apply_{int(asyncio.get_event_loop().time())}.png")

            # NOTE: We do NOT auto-submit. User reviews the screenshot and submits manually.
            # To enable auto-submit, uncomment below:
            # submit_btn = await page.query_selector("button[aria-label='Submit application']")
            # if submit_btn:
            #     await submit_btn.click()
            #     logger.info("Easy Apply submitted.")

            logger.info(
                "Easy Apply form opened and filled. "
                "Check logs/ for screenshot. Submit manually or enable AUTO_SEND."
            )
            await page.wait_for_timeout(5000)  # Keep open briefly for review
            return True

        except Exception as e:
            logger.error(f"Easy Apply failed: {e}")
            return False
        finally:
            await browser.close()

    return asyncio.run(_run())


def log_application(job: dict, proposal: dict, method: str, status: str):
    """
    Write application attempt to a log file for auditing.
    """
    from memory.job_tracker import mark_applied
    mark_applied(
        url=job.get("url", ""),
        title=job.get("title", ""),
        company=job.get("company", ""),
        method=method,
        status=status,
        proposal_snippet=proposal.get("body", "")[:200]
    )