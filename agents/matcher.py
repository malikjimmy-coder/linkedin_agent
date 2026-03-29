"""
agents/matcher.py — LLM-powered skill matching engine.
Compares a job description against your skills profile and returns
a match score, matched/missing skills, and a recommendation.
"""

import json
import logging
import re
from config import SKILLS, MIN_MATCH_SCORE
from agents.llm_client import call_llm

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a technical recruiter assistant.
Your job is to analyze job descriptions and compare them against a candidate's skills.
Always respond with valid JSON only — no markdown, no explanation."""


def match_job(job: dict) -> dict:
    """
    Run skill matching for a single job dict.

    Returns:
        {
            match_score: int (0-100),
            matched_skills: list[str],
            missing_skills: list[str],
            key_requirements: list[str],
            recommendation: "apply" | "skip",
            reason: str
        }
    """
    description = job.get("description", "")
    title = job.get("title", "")
    company = job.get("company", "")

    if not description:
        logger.warning(f"No description for job: {title}")
        return _default_skip("No job description available")

    prompt = _build_prompt(title, company, description)

    try:
        raw = call_llm(prompt, system=SYSTEM_PROMPT)
        result = _parse_json_response(raw)
        result["recommendation"] = "apply" if result.get("match_score", 0) >= MIN_MATCH_SCORE else "skip"

        logger.info(
            f"Match result for '{title}': score={result['match_score']}, "
            f"recommendation={result['recommendation']}"
        )
        return result

    except Exception as e:
        logger.error(f"Matching failed for '{title}': {e}")
        return _default_skip(f"LLM error: {str(e)}")


def _build_prompt(title: str, company: str, description: str) -> str:
    skills_summary = json.dumps(SKILLS, indent=2)

    return f"""
Analyze this job posting and compare it against the candidate's skills profile.

JOB TITLE: {title}
COMPANY: {company}

JOB DESCRIPTION:
{description[:4000]}

CANDIDATE SKILLS PROFILE:
{skills_summary}

Return ONLY a JSON object with this exact structure:
{{
  "match_score": <integer 0-100>,
  "matched_skills": ["skill1", "skill2", ...],
  "missing_skills": ["skill1", "skill2", ...],
  "key_requirements": ["req1", "req2", "req3"],
  "seniority_level": "junior | mid | senior | lead",
  "tech_stack": ["tech1", "tech2", ...],
  "reason": "<one sentence explaining the score>"
}}

Scoring guide:
- 90-100: Candidate is an excellent fit, matches most requirements
- 70-89: Good fit, has most required skills with minor gaps
- 50-69: Partial fit, has some relevant skills but notable gaps
- Below 50: Poor fit, major skill mismatch

Be strict and realistic. Do not inflate scores.
"""


def _parse_json_response(raw: str) -> dict:
    """Extract JSON from LLM response, handling markdown code blocks."""
    # Strip markdown code fences if present
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()
    # Find the JSON object
    match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    raise ValueError(f"No JSON found in response: {raw[:200]}")


def _default_skip(reason: str) -> dict:
    return {
        "match_score": 0,
        "matched_skills": [],
        "missing_skills": [],
        "key_requirements": [],
        "seniority_level": "unknown",
        "tech_stack": [],
        "recommendation": "skip",
        "reason": reason
    }