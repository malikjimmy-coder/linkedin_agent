"""
memory/job_tracker.py — SQLite-based job application tracker.
Tracks all processed jobs, prevents duplicate applications,
and stores results for the dashboard.
"""

import sqlite3
import logging
from datetime import datetime
from config import DB_PATH

logger = logging.getLogger(__name__)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Enable dict-like row access
    return conn


def init_db():
    """Create tables if they don't exist. Safe to call on every startup."""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT UNIQUE NOT NULL,
            title       TEXT,
            company     TEXT,
            location    TEXT,
            salary      TEXT,
            job_type    TEXT,
            easy_apply  BOOLEAN,
            scraped_at  TEXT,
            match_score INTEGER DEFAULT 0,
            matched_skills  TEXT,
            missing_skills  TEXT,
            recommendation  TEXT,
            status      TEXT DEFAULT 'pending',
            applied_at  TEXT,
            apply_method TEXT,
            proposal_snippet TEXT,
            notes       TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_jobs_url ON jobs(url);
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
    """)
    conn.commit()
    conn.close()
    logger.info("Database initialized.")


def is_already_processed(url: str) -> bool:
    """Return True if this job URL has already been scraped or applied to."""
    conn = get_connection()
    row = conn.execute("SELECT id FROM jobs WHERE url = ?", (url,)).fetchone()
    conn.close()
    return row is not None


def save_job(job: dict, match: dict):
    """Save a newly scraped + matched job to the database."""
    import json
    conn = get_connection()
    try:
        conn.execute("""
            INSERT OR IGNORE INTO jobs
                (url, title, company, location, salary, job_type, easy_apply,
                 scraped_at, match_score, matched_skills, missing_skills, recommendation)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job.get("url", ""),
            job.get("title", ""),
            job.get("company", ""),
            job.get("location", ""),
            job.get("salary", ""),
            job.get("job_type", ""),
            job.get("easy_apply", False),
            datetime.now().isoformat(),
            match.get("match_score", 0),
            json.dumps(match.get("matched_skills", [])),
            json.dumps(match.get("missing_skills", [])),
            match.get("recommendation", "skip")
        ))
        conn.commit()
        logger.info(f"Job saved: {job.get('title')} at {job.get('company')}")
    except Exception as e:
        logger.error(f"Failed to save job: {e}")
    finally:
        conn.close()


def mark_applied(
        url: str,
        title: str,
        company: str,
        method: str,
        status: str,
        proposal_snippet: str = ""
):
    """Update job record with application result."""
    conn = get_connection()
    conn.execute("""
        UPDATE jobs
        SET status = ?, applied_at = ?, apply_method = ?, proposal_snippet = ?
        WHERE url = ?
    """, (status, datetime.now().isoformat(), method, proposal_snippet, url))
    conn.commit()
    conn.close()
    logger.info(f"Job '{title}' at '{company}' marked as {status} via {method}")


def get_all_jobs(status_filter: str = None) -> list[dict]:
    """
    Return all jobs as a list of dicts.
    Optional status_filter: 'pending' | 'applied' | 'skipped' | 'error'
    """
    conn = get_connection()
    if status_filter:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE status = ? ORDER BY scraped_at DESC",
            (status_filter,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM jobs ORDER BY scraped_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    """Return summary statistics for the dashboard."""
    conn = get_connection()
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    applied = conn.execute("SELECT COUNT(*) FROM jobs WHERE status='applied'").fetchone()[0]
    skipped = conn.execute("SELECT COUNT(*) FROM jobs WHERE status='skipped'").fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM jobs WHERE status='pending'").fetchone()[0]
    avg_score = conn.execute(
        "SELECT AVG(match_score) FROM jobs WHERE match_score > 0"
    ).fetchone()[0]
    conn.close()
    return {
        "total": total,
        "applied": applied,
        "skipped": skipped,
        "pending": pending,
        "avg_score": round(avg_score or 0, 1)
    }