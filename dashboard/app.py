"""
dashboard/app.py — Streamlit review dashboard.
Run with: streamlit run dashboard/app.py

Shows all processed jobs, match scores, proposals, and application status.
"""

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
from memory.job_tracker import get_all_jobs, get_stats, init_db

# ─── Page Config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="LinkedIn Agent Dashboard",
    page_icon="🤖",
    layout="wide"
)

st.markdown("""
<style>
    .metric-card {
        background: #f8f9fa;
        border-radius: 8px;
        padding: 16px;
        border: 1px solid #e9ecef;
        text-align: center;
    }
    .score-high { color: #198754; font-weight: 700; }
    .score-mid  { color: #fd7e14; font-weight: 700; }
    .score-low  { color: #dc3545; font-weight: 700; }
    .status-applied  { background: #d1e7dd; color: #0a3622; padding: 2px 8px; border-radius: 4px; }
    .status-skipped  { background: #e2e3e5; color: #383d41; padding: 2px 8px; border-radius: 4px; }
    .status-pending  { background: #fff3cd; color: #856404; padding: 2px 8px; border-radius: 4px; }
</style>
""", unsafe_allow_html=True)

# ─── Header ───────────────────────────────────────────────────────────────────
st.title("🤖 LinkedIn Job Agent — Dashboard")
st.caption("Review jobs processed by your AI agent")

# ─── Init DB ──────────────────────────────────────────────────────────────────
init_db()

# ─── Stats Row ────────────────────────────────────────────────────────────────
stats = get_stats()
col1, col2, col3, col4, col5 = st.columns(5)

col1.metric("Total Jobs", stats["total"])
col2.metric("Applied", stats["applied"])
col3.metric("Skipped", stats["skipped"])
col4.metric("Pending Review", stats["pending"])
col5.metric("Avg Match Score", f"{stats['avg_score']}%")

st.divider()

# ─── Filter Controls ──────────────────────────────────────────────────────────
col_f1, col_f2, col_f3 = st.columns([2, 2, 4])
with col_f1:
    status_filter = st.selectbox(
        "Filter by status",
        ["All", "pending", "applied", "skipped", "error"]
    )
with col_f2:
    min_score = st.slider("Min match score", 0, 100, 0)

# ─── Job List ─────────────────────────────────────────────────────────────────
filter_val = None if status_filter == "All" else status_filter
jobs = get_all_jobs(status_filter=filter_val)
jobs = [j for j in jobs if j.get("match_score", 0) >= min_score]

if not jobs:
    st.info("No jobs found. Run `python main.py` with some LinkedIn URLs to get started.")
else:
    st.write(f"Showing **{len(jobs)}** jobs")

    for job in jobs:
        score = job.get("match_score", 0)
        score_class = (
            "score-high" if score >= 80 else
            "score-mid" if score >= 60 else
            "score-low"
        )
        status = job.get("status", "pending")

        with st.expander(
                f"**{job.get('title', 'Unknown')}** — {job.get('company', 'Unknown')}  "
                f"| Score: {score}% | {status.upper()}"
        ):
            col_a, col_b = st.columns([3, 2])

            with col_a:
                st.markdown(f"**🏢 Company:** {job.get('company', 'N/A')}")
                st.markdown(f"**📍 Location:** {job.get('location', 'N/A')}")
                st.markdown(f"**💼 Type:** {job.get('job_type', 'N/A')}")
                st.markdown(f"**💰 Salary:** {job.get('salary', 'Not mentioned')}")
                st.markdown(f"**⚡ Easy Apply:** {'Yes' if job.get('easy_apply') else 'No'}")
                st.markdown(f"**📅 Scraped:** {job.get('scraped_at', 'N/A')[:16]}")
                if job.get("applied_at"):
                    st.markdown(f"**✅ Applied:** {job.get('applied_at', '')[:16]} via {job.get('apply_method', '')}")
                st.markdown(f"**🔗 URL:** [{job.get('url', '')}]({job.get('url', '')})")

            with col_b:
                st.markdown(f"**Match Score:** <span class='{score_class}'>{score}%</span>", unsafe_allow_html=True)

                matched = job.get("matched_skills", "[]")
                missing = job.get("missing_skills", "[]")

                try:
                    matched_list = json.loads(matched) if isinstance(matched, str) else matched
                    missing_list = json.loads(missing) if isinstance(missing, str) else missing
                except Exception:
                    matched_list, missing_list = [], []

                if matched_list:
                    st.markdown("**✅ Matched Skills:**")
                    st.success(", ".join(matched_list))
                if missing_list:
                    st.markdown("**❌ Missing Skills:**")
                    st.warning(", ".join(missing_list))

            if job.get("proposal_snippet"):
                st.markdown("**📝 Proposal Preview:**")
                st.text(job.get("proposal_snippet", ""))

# ─── Sidebar: Quick Run ───────────────────────────────────────────────────────
with st.sidebar:
    st.subheader("⚡ Quick Run")
    st.caption("Add a LinkedIn job URL to process it immediately")

    url_input = st.text_area("LinkedIn job URL(s)", height=100, placeholder="https://www.linkedin.com/jobs/view/...")

    if st.button("🚀 Run Agent", type="primary", use_container_width=True):
        urls = [u.strip() for u in url_input.strip().split("\n") if u.strip()]
        if urls:
            st.info(f"Processing {len(urls)} URL(s)... Check your terminal for progress.")
            # Note: Actual run happens in terminal via main.py
            # This just shows the command
            st.code(f"python main.py {' '.join(urls)}")
        else:
            st.warning("Please enter at least one URL.")

    st.divider()
    st.subheader("📖 How to use")
    st.markdown("""
    1. Find jobs on LinkedIn
    2. Copy the job page URLs
    3. Run in terminal:
    ```bash
    python main.py https://linkedin.com/jobs/view/...
    ```
    4. Review proposals here
    5. Approve → application is sent
    """)

    st.divider()
    if st.button("🔄 Refresh Data", use_container_width=True):
        st.rerun()