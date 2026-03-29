"""
agents/writer.py — LLM-powered cover letter and job proposal generator.
Writes tailored, concise applications based on matched skills and JD.
"""

import logging
from config import YOUR_NAME, YOUR_EMAIL, YOUR_LOCATION, BIO, SKILLS
from agents.llm_client import call_llm

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are an expert technical job application writer.
You write concise, professional, and personalized cover letters and proposals
for software developers. Avoid clichés. Be direct, specific, and confident.
Focus on concrete skills and relevant experience."""


def write_proposal(job: dict, match: dict, style: str = "cover_letter") -> dict:
    """
    Generate a tailored job application.

    Args:
        job: Parsed job dict from scraper
        match: Match result dict from matcher
        style: "cover_letter" | "email" | "upwork_proposal"

    Returns:
        {
            subject: str,
            body: str,
            style: str
        }
    """
    title = job.get("title", "the position")
    company = job.get("company", "your company")
    matched = match.get("matched_skills", [])
    requirements = match.get("key_requirements", [])
    score = match.get("match_score", 0)
    tech_stack = match.get("tech_stack", [])

    prompt = _build_prompt(title, company, matched, requirements, tech_stack, style)

    try:
        body = call_llm(prompt, system=SYSTEM_PROMPT)
        subject = _generate_subject(title, company, style)

        logger.info(f"Proposal written for '{title}' at '{company}' (score: {score})")
        return {
            "subject": subject,
            "body": body.strip(),
            "style": style
        }

    except Exception as e:
        logger.error(f"Writer failed for '{title}': {e}")
        return {
            "subject": f"Application for {title}",
            "body": f"Error generating proposal: {e}",
            "style": style
        }


def _build_prompt(
        title: str,
        company: str,
        matched_skills: list,
        requirements: list,
        tech_stack: list,
        style: str
) -> str:

    skills_str = ", ".join(matched_skills) if matched_skills else "Flutter, Android, Python"
    reqs_str = "\n".join(f"- {r}" for r in requirements) if requirements else "- Mobile/backend development"
    stack_str = ", ".join(tech_stack) if tech_stack else "mobile and backend technologies"

    style_instructions = {
        "cover_letter": (
            "Write a professional cover letter. "
            "Format: Opening (1 sentence), "
            "Body (2 paragraphs about relevant skills), "
            "Closing (1 sentence with call to action). "
            "Total length: 180-220 words. No 'Dear Hiring Manager' — use a direct opening."
        ),
        "email": (
            "Write a short professional email to apply for this job. "
            "Format: 3 short paragraphs. "
            "Total length: 120-150 words. Friendly but professional tone."
        ),
        "upwork_proposal": (
            "Write an Upwork job proposal. "
            "Start with a specific line about the job (not 'Hello'). "
            "Mention 2-3 directly relevant experiences. "
            "End with a clear next step question. "
            "Total length: 150-180 words. Conversational but professional."
        )
    }

    instructions = style_instructions.get(style, style_instructions["cover_letter"])

    return f"""
Write a job application for the following position.

POSITION: {title}
COMPANY: {company}
KEY REQUIREMENTS FROM JD:
{reqs_str}
TECH STACK MENTIONED: {stack_str}

CANDIDATE INFO:
Name: {YOUR_NAME}
Location: {YOUR_LOCATION}
Background: {BIO.strip()}
Matched skills for this role: {skills_str}

FULL SKILLS REFERENCE:
- Flutter: Android, iOS, Web (Dart, BLoC, Provider, GetX, Riverpod)
- Android Native: Kotlin, Java, Jetpack Compose, MVVM, Room DB
- Python: FastAPI, Django, REST APIs, CI/CD, Docker, GitHub Actions

WRITING INSTRUCTIONS:
{instructions}

Important:
- Be specific — mention actual technologies, not vague claims
- Show confidence without arrogance
- Do NOT use: "I am passionate about...", "I am a quick learner", "team player"
- Write as {YOUR_NAME}, in first person
"""


def _generate_subject(title: str, company: str, style: str) -> str:
    if style == "email":
        return f"Application for {title} — {YOUR_NAME}"
    elif style == "upwork_proposal":
        return f"Flutter/Android/Python Developer — {title}"
    else:
        return f"Cover Letter: {title} at {company}"