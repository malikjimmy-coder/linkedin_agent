# LinkedIn Job Agent

An AI-powered agent that searches LinkedIn for mobile/Android/Flutter developer jobs, scrapes job details, scores them against your skills profile using an LLM, writes tailored proposals, and sends applications — with human approval built in.

## Features

- **Automated job search** — searches LinkedIn by keyword, location, job type, and date
- **Skill matching** — LLM scores each job 0-100 against your skills profile
- **Proposal writing** — generates tailored cover letters, emails, or Upwork proposals
- **Human-in-the-loop** — you review and approve every application before anything is sent
- **Easy Apply support** — fills LinkedIn Easy Apply forms automatically
- **Job tracker** — SQLite deduplicates jobs and tracks application status across runs
- **Dashboard** — Streamlit UI to review all processed jobs and proposals
- **Session persistence** — LinkedIn login is saved after the first run (no re-login needed)
- **Free LLM support** — works with Ollama locally (no API key required)

---

## Project Structure

```
linkedin_agent/
├── search.py              # Step 1: Search LinkedIn → export job listings to CSV
├── main.py                # Step 2: Scrape, match, propose, apply
├── config.py              # Your profile, skills, and search preferences
├── requirements.txt
├── .env.example           # Copy to .env and fill in your credentials
│
├── agents/
│   ├── job_searcher.py    # Playwright: search LinkedIn, collect job URLs
│   ├── browser_agent.py   # Playwright: login + fetch individual job pages
│   ├── scraper.py         # Parse job HTML → structured job dict
│   ├── matcher.py         # LLM: score job against your skills (0-100)
│   ├── writer.py          # LLM: generate tailored cover letter / proposal
│   ├── sender.py          # Send via Gmail SMTP or LinkedIn Easy Apply
│   ├── orchestrator.py    # LangGraph state machine: full pipeline
│   └── llm_client.py      # Unified wrapper: Ollama / Anthropic / OpenAI
│
├── memory/
│   ├── job_tracker.py     # SQLite: track all jobs + application status
│   └── vector_store.py    # ChromaDB: skill embeddings
│
├── dashboard/
│   └── app.py             # Streamlit review dashboard
│
└── logs/                  # Auto-created: log files + Easy Apply screenshots
```

---

## Setup (One-Time)

### Prerequisites

- Python 3.10+
- A LinkedIn account (Google-linked recommended)
- [Ollama](https://ollama.com) for free local LLM — OR an Anthropic/OpenAI API key

### 1. Create and activate virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Install Playwright browser (one-time)

```bash
playwright install chromium
```

### 4. Create your `.env` file

```bash
cp .env.example .env
```

Open `.env` and fill in your values (see [Configuration Reference](#configuration-reference) below).

### 5. Edit your profile in `config.py`

Open `config.py` and update:

```python
YOUR_NAME     = "Your Name"
YOUR_EMAIL    = "you@example.com"
YOUR_LOCATION = "Your City, Country"
YEARS_EXP     = 3

SEARCH_KEYWORDS = [
    "Flutter developer",
    "Android developer",
    # add or remove as needed
]

LOCAL_LOCATIONS = [
    "Your City, Country",
]
```

### 6. Set up Ollama (free local LLM — recommended)

```bash
# 1. Download and install from https://ollama.com
# 2. Pull a model (one-time)
ollama pull llama3.2        # ~2GB, fast, good quality

# Ollama runs in the background automatically after install
```

Set in `.env`:
```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
```

---

## Two-Step Workflow

### Step 1 — Find Jobs (`search.py`)

Searches LinkedIn using your `config.py` preferences and exports job listings to a CSV file.

```bash
# Search using all preferences from config.py (recommended starting point)
python search.py

# Use a built-in keyword preset
python search.py --preset flutter
python search.py --preset android
python search.py --preset mobile
python search.py --preset python

# Override keywords manually
python search.py --keywords "flutter developer" --keywords "dart developer"

# Filter by location
python search.py --location "Pakistan"
python search.py --location "Germany" --remote

# Limit results per keyword
python search.py --limit 20

# Custom output filename
python search.py --csv my_jobs.csv

# Combine options
python search.py --preset flutter --remote --limit 30
```

**Keyword presets:**

| Preset | Keywords searched |
|--------|------------------|
| `flutter` | Flutter developer, Flutter Android developer, Flutter iOS developer |
| `android` | Android developer, Android Kotlin developer, Jetpack Compose developer |
| `mobile` | mobile app developer Flutter, cross platform mobile developer |
| `python` | Python backend developer, FastAPI developer, Django developer |

Output: a timestamped CSV like `jobs_20260328_211808.csv`

---

### Step 2 — Process Jobs (`main.py`)

Scrapes each job page, scores it against your skills, generates a proposal, and optionally sends the application.

```bash
# Process jobs from a CSV exported by search.py
python main.py --file jobs_20260328_211808.csv

# Dry run: scrape + score only, no proposals or sending
python main.py --dry-run --file jobs_20260328_211808.csv

# Dry run and save scored results to a new CSV
python main.py --dry-run --file jobs.csv --export-csv results.csv

# Process a single job URL directly
python main.py https://www.linkedin.com/jobs/view/1234567890/

# Multiple URLs at once
python main.py https://linkedin.com/jobs/view/111 https://linkedin.com/jobs/view/222

# Run Chromium in background (no visible window)
python main.py --headless --file jobs.csv
```

**Flags:**

| Flag | Description |
|------|-------------|
| `--file / -f` | CSV from `search.py` or plain text file with one URL per line |
| `--dry-run` | Scrape and score only — no proposals or sending |
| `--headless` | Run Chromium without a visible window |
| `--export-csv / -o` | Save dry-run results to CSV |

---

### Step 3 — Review and Approve

When `AUTO_SEND=false` (default), the agent pauses at each qualifying job and shows you the proposal:

```
════════════════════════════════════════════════════════════
  JOB:     Flutter Developer at Acme Corp
  SCORE:   84% — Strong Flutter and Dart skills match
  MATCHED: Flutter, Dart, BLoC, Firebase, REST API
  MISSING: Swift
  EASY APPLY: Yes
  URL:     https://www.linkedin.com/jobs/view/...
────────────────────────────────────────────────────────────
  SUBJECT: Cover Letter: Flutter Developer at Acme Corp
────────────────────────────────────────────────────────────
  [generated cover letter here]
════════════════════════════════════════════════════════════

  Send this application? [y/n/e(dit)]:
```

- `y` — send the application
- `n` — skip this job
- `e` — edit the proposal before sending

---

### Step 4 — Dashboard

```bash
streamlit run dashboard/app.py
```

Opens at `http://localhost:8501`. Shows all processed jobs, match scores, matched/missing skills, and application status with filters.

---

## Agent Pipeline

```
search.py → jobs CSV
                │
                ▼
          Browser (Playwright)
          Login to LinkedIn once → session saved
          Fetch full job pages
                │
                ▼
          Scraper
          Extract: title, company, location, salary,
                   description, Easy Apply flag
                │
                ▼
          Matcher (LLM)
          Score 0-100 vs your skills profile
                │
         score ≥ MIN_MATCH_SCORE?
          ┌─────┴──────┐
         YES            NO
          │              │
          ▼              ▼
       Writer          Save → skipped
       Generate
       tailored proposal
          │
          ▼
       Review (human)
       [y]es / [n]o / [e]dit
          │
         YES
          │
          ▼
        Sender
        Easy Apply  OR  Gmail SMTP
          │
          ▼
        Tracker (SQLite)
        Saved → Dashboard
```

---

## Configuration Reference

### `.env` Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LOGIN_MODE` | `google` | `google` or `email` |
| `LINKEDIN_EMAIL` | — | Required only if `LOGIN_MODE=email` |
| `LINKEDIN_PASSWORD` | — | Required only if `LOGIN_MODE=email` |
| `LLM_PROVIDER` | `ollama` | `ollama` \| `anthropic` \| `openai` |
| `OLLAMA_MODEL` | `llama3.2` | Ollama model to use |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server address |
| `ANTHROPIC_API_KEY` | — | Required if `LLM_PROVIDER=anthropic` |
| `OPENAI_API_KEY` | — | Required if `LLM_PROVIDER=openai` |
| `LLM_MODEL` | provider default | Override the specific model name |
| `EMAIL_FROM` | — | Gmail address used for outgoing email |
| `EMAIL_APP_PASSWORD` | — | Gmail App Password (not your login password) |
| `MIN_MATCH_SCORE` | `65` | Skip jobs below this score (0-100) |
| `AUTO_SEND` | `false` | Skip human review and auto-send applications |
| `SESSION_DIR` | `/tmp/linkedin-agent-session` | Where to save the LinkedIn browser session |

### `config.py` Variables

| Variable | Description |
|----------|-------------|
| `SEARCH_KEYWORDS` | List of job titles to search |
| `LOCAL_LOCATIONS` | Cities/countries for local job search |
| `INCLUDE_REMOTE_GLOBAL` | `True` to also search worldwide remote jobs |
| `REMOTE_COUNTRIES` | Restrict remote search to specific countries (empty = worldwide) |
| `PREFERRED_JOB_TYPE` | `full_time` \| `contract` \| `part_time` \| `""` (any) |
| `DATE_POSTED` | `past_24h` \| `past_week` \| `past_month` \| `any` |
| `JOBS_PER_SEARCH` | Max jobs collected per keyword per location |

---

## LLM Provider Options

### Ollama — Free, Local (Recommended)

No API key needed. Runs entirely on your machine.

```bash
# Install from https://ollama.com, then:
ollama pull llama3.2          # ~2GB, fast
ollama pull llama3.1:8b       # larger, better reasoning
```

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
```

### Anthropic Claude — Paid (~$0.01/job)

```bash
pip install anthropic
```

```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

### OpenAI — Paid (~$0.01/job)

```bash
pip install openai
```

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

---

## Gmail App Password Setup

Required only if you want the agent to send emails.

1. Enable 2-Factor Authentication on your Google account
2. Go to: **Google Account → Security → 2-Step Verification → App passwords**
3. Generate a password for "Mail"
4. Add to `.env`:
   ```env
   EMAIL_FROM=you@gmail.com
   EMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
   ```

---

## Tips

- **Always start with `--dry-run`** to see match scores without sending anything
- **Keep `AUTO_SEND=false`** until you trust the LLM output
- **First run** opens a browser for LinkedIn login — complete it once, session is saved forever
- **Duplicate prevention** — jobs already in the database are automatically skipped on re-runs
- **Check `logs/`** for screenshots if Easy Apply fails
- **Lower `MIN_MATCH_SCORE=55`** in `.env` if you want to see more matches
- CSVs from `search.py` can be re-processed anytime with `main.py`
