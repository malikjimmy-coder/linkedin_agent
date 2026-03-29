"""
agents/orchestrator.py — LangGraph state machine orchestrating the full pipeline.

Flow per job URL:
  scrape → match → [apply | skip] → save → done

Each node is a pure function operating on AgentState.
"""

import json
import logging
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, END

from agents.scraper import parse_job
from agents.matcher import match_job
from agents.writer import write_proposal
from agents.sender import send_email, attempt_easy_apply, log_application
from memory.job_tracker import init_db, is_already_processed, save_job
from config import MIN_MATCH_SCORE, AUTO_SEND, YOUR_EMAIL

logger = logging.getLogger(__name__)


# ─── State Schema ─────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    """Shared state passed between all graph nodes."""
    page_data: dict       # Raw HTML from browser
    job: dict             # Parsed job details
    match: dict           # Match score and analysis
    proposal: dict        # Generated cover letter
    action: str           # "apply" | "skip" | "error"
    send_method: str      # "email" | "easy_apply" | "manual"
    send_status: str      # "sent" | "failed" | "pending_review"
    error: str            # Error message if any step fails


# ─── Nodes ────────────────────────────────────────────────────────────────────

def node_scrape(state: AgentState) -> AgentState:
    """Parse job details from raw page HTML."""
    try:
        job = parse_job(state["page_data"])
        logger.info(f"[scrape] '{job['title']}' at '{job['company']}'")
        return {**state, "job": job}
    except Exception as e:
        logger.error(f"[scrape] failed: {e}")
        return {**state, "job": {}, "action": "error", "error": str(e)}


def node_match(state: AgentState) -> AgentState:
    """Run skill matching against the job description."""
    if state.get("action") == "error":
        return state
    try:
        match = match_job(state["job"])
        action = match.get("recommendation", "skip")
        logger.info(
            f"[match] score={match['match_score']} → {action} | "
            f"{match.get('reason', '')}"
        )
        return {**state, "match": match, "action": action}
    except Exception as e:
        logger.error(f"[match] failed: {e}")
        return {**state, "match": {}, "action": "error", "error": str(e)}


def node_write(state: AgentState) -> AgentState:
    """Generate a tailored proposal for the job."""
    if state.get("action") != "apply":
        return state
    try:
        job = state["job"]
        match = state["match"]

        # Choose style based on job type
        if job.get("easy_apply"):
            style = "cover_letter"
        elif "upwork" in job.get("url", "").lower():
            style = "upwork_proposal"
        else:
            style = "email"

        proposal = write_proposal(job, match, style=style)
        logger.info(f"[write] Proposal generated ({style}) for '{job['title']}'")
        return {**state, "proposal": proposal}
    except Exception as e:
        logger.error(f"[write] failed: {e}")
        return {**state, "proposal": {}, "action": "error", "error": str(e)}


def node_review(state: AgentState) -> AgentState:
    """
    Human-in-the-loop review step.
    In AUTO_SEND=false mode, prints proposal and asks for approval.
    In AUTO_SEND=true mode, automatically approves.
    """
    if state.get("action") != "apply":
        return state

    job = state["job"]
    proposal = state.get("proposal", {})
    match = state.get("match", {})

    print("\n" + "═" * 60)
    print(f"  JOB:     {job.get('title')} at {job.get('company')}")
    print(f"  SCORE:   {match.get('match_score')}% — {match.get('reason', '')}")
    print(f"  MATCHED: {', '.join(match.get('matched_skills', []))}")
    print(f"  MISSING: {', '.join(match.get('missing_skills', []))}")
    print(f"  EASY APPLY: {'Yes' if job.get('easy_apply') else 'No'}")
    print(f"  URL:     {job.get('url', '')}")
    print("─" * 60)
    print(f"  SUBJECT: {proposal.get('subject', '')}")
    print("─" * 60)
    print(proposal.get("body", ""))
    print("═" * 60)

    if AUTO_SEND:
        logger.info("[review] AUTO_SEND=true — auto-approving")
        return {**state, "send_status": "approved"}

    # Interactive approval
    choice = input("\n  Send this application? [y/n/e(dit)]: ").strip().lower()

    if choice == "y":
        return {**state, "send_status": "approved"}
    elif choice == "e":
        new_body = input("  Paste edited proposal body (end with 'END' on new line):\n")
        lines = []
        while True:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        edited_proposal = {**proposal, "body": "\n".join(lines)}
        return {**state, "proposal": edited_proposal, "send_status": "approved"}
    else:
        logger.info("[review] User skipped application.")
        return {**state, "action": "skip", "send_status": "skipped_by_user"}


def node_send(state: AgentState) -> AgentState:
    """Send the application via email or Easy Apply."""
    if state.get("action") != "apply" or state.get("send_status") != "approved":
        return state

    job = state["job"]
    proposal = state.get("proposal", {})
    send_method = "unknown"
    send_status = "failed"

    try:
        if job.get("easy_apply"):
            # LinkedIn Easy Apply
            success = attempt_easy_apply(job["url"], proposal.get("body", ""))
            send_method = "easy_apply"
            send_status = "sent" if success else "failed"

        elif YOUR_EMAIL:
            # Send to your own email (forwarding / record keeping)
            # Replace YOUR_EMAIL with recruiter email if available
            success = send_email(
                to_address=YOUR_EMAIL,
                subject=proposal.get("subject", "Job Application"),
                body=proposal.get("body", "")
            )
            send_method = "email"
            send_status = "sent" if success else "failed"

        else:
            # No send method — save for manual submission
            send_method = "manual"
            send_status = "pending_manual"
            logger.warning("[send] No send method configured — saved for manual review.")

    except Exception as e:
        logger.error(f"[send] failed: {e}")
        send_status = "error"

    return {**state, "send_method": send_method, "send_status": send_status}


def node_save(state: AgentState) -> AgentState:
    """Persist results to the job tracker database."""
    job = state.get("job", {})
    match = state.get("match", {})
    proposal = state.get("proposal", {})
    action = state.get("action", "skip")
    send_method = state.get("send_method", "none")
    send_status = state.get("send_status", "none")

    if job.get("url"):
        save_job(job, match)
        if action == "apply":
            log_application(job, proposal, send_method, send_status)

    logger.info(f"[save] Completed for '{job.get('title', 'unknown')}' — {action}/{send_status}")
    return state


# ─── Routing ──────────────────────────────────────────────────────────────────

def route_after_match(state: AgentState) -> str:
    """Decide next node after matching."""
    action = state.get("action", "skip")
    if action == "apply":
        return "write"
    return "save"  # Skip directly to save


def route_after_review(state: AgentState) -> str:
    """Decide whether to send or save after human review."""
    if state.get("send_status") == "approved":
        return "send"
    return "save"


# ─── Build Graph ──────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("scrape", node_scrape)
    graph.add_node("match", node_match)
    graph.add_node("write", node_write)
    graph.add_node("review", node_review)
    graph.add_node("send", node_send)
    graph.add_node("save", node_save)

    graph.set_entry_point("scrape")

    graph.add_edge("scrape", "match")
    graph.add_conditional_edges("match", route_after_match, {
        "write": "write",
        "save": "save"
    })
    graph.add_edge("write", "review")
    graph.add_conditional_edges("review", route_after_review, {
        "send": "send",
        "save": "save"
    })
    graph.add_edge("send", "save")
    graph.add_edge("save", END)

    return graph.compile()


# ─── Runner ───────────────────────────────────────────────────────────────────

def run_pipeline(page_data_list: list[dict]) -> list[dict]:
    """
    Run the full pipeline for a list of page_data dicts.
    Returns list of final states for each job.
    """
    init_db()
    app = build_graph()
    results = []

    for i, page_data in enumerate(page_data_list):
        url = page_data.get("url", "unknown")
        logger.info(f"\n[{i+1}/{len(page_data_list)}] Processing: {url}")

        # Skip duplicates
        if is_already_processed(url):
            logger.info(f"[skip] Already processed: {url}")
            continue

        initial_state: AgentState = {
            "page_data": page_data,
            "job": {},
            "match": {},
            "proposal": {},
            "action": "pending",
            "send_method": "",
            "send_status": "",
            "error": ""
        }

        final_state = app.invoke(initial_state)
        results.append(final_state)

    return results