"""
config.py — Your profile + search preferences.
Edit this file to personalize everything. All search variables are here.
"""

from dotenv import load_dotenv
import os

load_dotenv()

# ─── Your Identity ─────────────────────────────────────────────────────────────
YOUR_NAME     = "Muhammad Jamal Fayyaz"
YOUR_EMAIL    = os.getenv("EMAIL_FROM", "")
YOUR_LOCATION = "Islamabad, Pakistan"
YEARS_EXP     = 6

# ─── Your Skills Profile ───────────────────────────────────────────────────────
SKILLS = {
    "flutter": {
        "platforms": ["Android", "iOS", "Web"],
        "tools": ["Dart", "BLoC", "Provider", "GetX", "Riverpod"],
        "features": [
            "Custom UI components", "State management", "REST API integration",
            "Firebase integration", "Push notifications", "In-app purchases",
            "App Store & Play Store deployment", "Responsive web layouts"
        ]
    },
    "android_native": {
        "languages": ["Kotlin", "Java"],
        "frameworks": ["Jetpack Compose", "Android SDK", "MVVM", "Room DB"],
        "tools": ["Android Studio", "Gradle", "ProGuard"]
    },
    "python": {
        "type": "Backend + DevOps",
        "frameworks": ["FastAPI", "Django", "Flask"],
        "areas": [
            "REST API development", "Database design (PostgreSQL, SQLite)",
            "CI/CD pipelines", "GitHub Actions", "Docker", "Unit testing"
        ]
    }
}

BIO = f"""
{YEARS_EXP}+ year mobile and backend developer based in {YOUR_LOCATION}.
Specializes in Flutter (Android, iOS, Web), Android Native (Kotlin/Java),
and Python backend. Has shipped production apps on Play Store and App Store.
"""

# ─── Job Search Preferences ────────────────────────────────────────────────────
# These control what search.py looks for. Change anytime without touching code.

# Keywords to search — ordered by priority
SEARCH_KEYWORDS = [
    "Flutter developer",
    "Flutter Android developer",
    "Android developer",
    "Android Kotlin developer",
    "mobile app developer Flutter",
    "cross platform mobile developer",
    "Jetpack Compose developer",
]

# Local locations (Islamabad / Rawalpindi area)
LOCAL_LOCATIONS = [
    "Islamabad, Pakistan",
    "Rawalpindi, Pakistan",
    "Pakistan",
]

# Remote: search globally, not locked to a country
# Set to True to include worldwide remote jobs
INCLUDE_REMOTE_GLOBAL = True

# Optional: restrict remote to specific countries
# Set to [] to search ALL countries (recommended)
REMOTE_COUNTRIES = []   # e.g. ["United States", "United Kingdom", "Germany"]

# Job type filter: "full_time" | "contract" | "part_time" | "" (any)
PREFERRED_JOB_TYPE = "full_time"

# How far back to look: "past_24h" | "past_week" | "past_month" | "any"
DATE_POSTED = "past_week"

# Max jobs to collect per keyword per location
JOBS_PER_SEARCH = 25

# Minimum match score to apply (0-100)
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "65"))

# ─── Agent Settings ────────────────────────────────────────────────────────────
AUTO_SEND    = os.getenv("AUTO_SEND", "false").lower() == "true"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

# ─── Session & Paths ───────────────────────────────────────────────────────────
SESSION_DIR    = os.getenv("SESSION_DIR", "/tmp/linkedin-agent-session")
DB_PATH        = "memory/jobs.db"
VECTOR_DB_PATH = "memory/chroma_db"
LOG_PATH       = "logs/agent.log"