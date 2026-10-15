"""
config.py — Netra-Screen backend configuration.
Supports MongoDB Atlas, GridFS image persistence, Render WSGI deployment, and CORS origin controls.
"""
import os
import sys
import logging
from pathlib import Path

# Resolve configuration relative to the repository, independent of the shell's
# current directory (for example, gunicorn --chdir services/backend).
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parents[1]

# Load local .env if present. Environment variables supplied by the host keep
# precedence over values in the file.
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env", override=False)
    load_dotenv(PROJECT_DIR / ".env", override=False)
except ImportError:
    pass

# ── Environment & Logging ───────────────────────────────────────────────────
ENVIRONMENT = os.getenv("ENVIRONMENT", "production" if os.getenv("RENDER") else "development").lower()
IS_PRODUCTION = ENVIRONMENT in ("production", "prod") or bool(os.getenv("RENDER"))

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO" if IS_PRODUCTION else "DEBUG").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("netrascreen.config")

# ── Database (MongoDB Atlas) ────────────────────────────────────────────────
MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "netrascreen").strip() or "netrascreen"

# SQLite compatibility path for migration tooling only
SQLITE_DB_PATH = os.getenv("SQLITE_DB_PATH", os.getenv("DB_PATH", str(BASE_DIR / "netra.db")))

# ── Auth & Security ─────────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise RuntimeError(
            "FATAL: SECRET_KEY environment variable is required in production. "
            "Generate a secure key with: python -c 'import secrets; print(secrets.token_hex(32))'"
        )
    else:
        # Predictable stable key for local development to keep sessions valid across restarts
        SECRET_KEY = "dev-secret-key-netrascreen-local-change-in-production"
        logger.warning("Using development fallback SECRET_KEY. Configure SECRET_KEY in production.")

JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "12"))

# ── CORS Origins ────────────────────────────────────────────────────────────
raw_cors = os.getenv("CORS_ORIGINS", "")
if raw_cors.strip():
    CORS_ORIGINS = [orig.strip() for orig in raw_cors.split(",") if orig.strip()]
else:
    CORS_ORIGINS = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ]

# Public frontend origin. Loopback is fine for local UI, but QR codes and patient
# emails must use a phone-reachable HTTPS origin (see PUBLIC_REPORT_BASE_URL).
default_public_app_url = "https://netrascreen.vercel.app" if IS_PRODUCTION else "http://127.0.0.1:5174"
PUBLIC_APP_URL = os.getenv("PUBLIC_APP_URL", default_public_app_url).strip().rstrip("/")
# Alias used by patient notification emails (report page + unsubscribe links).
APP_PUBLIC_URL = os.getenv("APP_PUBLIC_URL", PUBLIC_APP_URL).strip().rstrip("/") or PUBLIC_APP_URL
# Optional absolute API origin for unsubscribe links when the frontend does not proxy /api.
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "").strip().rstrip("/")


def _is_loopback_url(url: str) -> bool:
    lowered = (url or "").lower()
    return any(host in lowered for host in ("127.0.0.1", "localhost", "0.0.0.0", "[::1]"))


# Patient-facing report links (PDF QR + status emails). Never emit loopback here —
# phones outside this machine cannot open 127.0.0.1.
_default_report_base = os.getenv("PUBLIC_REPORT_BASE_URL", "").strip().rstrip("/")
if _default_report_base:
    PUBLIC_REPORT_BASE_URL = _default_report_base
elif not _is_loopback_url(PUBLIC_APP_URL):
    PUBLIC_REPORT_BASE_URL = PUBLIC_APP_URL
else:
    PUBLIC_REPORT_BASE_URL = "https://netrascreen.vercel.app"
    logger.warning(
        "PUBLIC_APP_URL is loopback (%s). QR codes and patient emails will use %s "
        "so links work globally. Set PUBLIC_REPORT_BASE_URL to override.",
        PUBLIC_APP_URL,
        PUBLIC_REPORT_BASE_URL,
    )

# ── Patient status email (optional SMTP) ─────────────────────────────────────
# Sender defaults to the project mailbox; set SMTP_PASSWORD (app password) locally.
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", os.getenv("SMTP_USERNAME", "navixa55@gmail.com")).strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM = os.getenv("SMTP_FROM", "navixa55@gmail.com").strip()
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("true", "1", "yes")
NOTIFICATIONS_ENABLED = os.getenv("NOTIFICATIONS_ENABLED", "true").lower() in ("true", "1", "yes")
NOTIFICATIONS_MAX_ATTEMPTS = int(os.getenv("NOTIFICATIONS_MAX_ATTEMPTS", "3"))
# Tests set NOTIFICATIONS_SYNC=true so background threads are not required.
NOTIFICATIONS_SYNC = os.getenv("NOTIFICATIONS_SYNC", "").lower() in ("true", "1", "yes")

# ── Competition / Demo Mutation Controls ────────────────────────────────────
# In production, simulation mutations (e.g. generating 100 fake cases) are disabled by default
# unless explicitly opted into via ALLOW_DEMO_MUTATIONS=true or COMPETITION_MODE=true.
ALLOW_DEMO_MUTATIONS = os.getenv("ALLOW_DEMO_MUTATIONS", "").lower() in ("true", "1", "yes") or \
                       os.getenv("COMPETITION_MODE", "").lower() in ("true", "1", "yes")

# ── Network & Server ────────────────────────────────────────────────────────
PORT = int(os.getenv("PORT", "5001"))
HOST = os.getenv("HOST", "0.0.0.0")

# ── Image upload & limits ────────────────────────────────────────────────────
MAX_UPLOAD_BYTES = 15 * 1024 * 1024   # 15 MB
ALLOWED_MIME = {"image/jpeg", "image/png", "image/jpg"}
MAX_IMAGE_PIXELS = 20_000_000
QC_MAX_DIMENSION = 1024

# ── Image quality thresholds ────────────────────────────────────────────────
# Fundus photographs naturally contain broad, smooth regions. A generic-photo
# Laplacian cutoff of 60 rejected usable retinal images (commonly scoring 10-30).
# Keep these environment-overridable so a validated camera workflow can tune them.
BLUR_THRESHOLD = float(os.getenv("BLUR_THRESHOLD", "10.0"))
BRIGHTNESS_MIN = float(os.getenv("BRIGHTNESS_MIN", "40.0"))
BRIGHTNESS_MAX = float(os.getenv("BRIGHTNESS_MAX", "220.0"))
RETINA_CIRCLE_MIN_RATIO = float(os.getenv("RETINA_CIRCLE_MIN_RATIO", "0.20"))
RETINA_WARM_MIN_RATIO = float(os.getenv("RETINA_WARM_MIN_RATIO", "0.70"))
RETINA_COOL_MAX_RATIO = float(os.getenv("RETINA_COOL_MAX_RATIO", "0.12"))
RETINA_RED_DOMINANCE_MIN = float(os.getenv("RETINA_RED_DOMINANCE_MIN", "0.95"))
RETINA_HUE_PEAK_MIN = float(os.getenv("RETINA_HUE_PEAK_MIN", "0.65"))
RETINA_EDGE_MAX_RATIO = float(os.getenv("RETINA_EDGE_MAX_RATIO", "0.14"))

# ── AI / urgency & Model Service ─────────────────────────────────────────────
URGENT_GRADE_THRESHOLD = 3         # grade >= this → urgent
URGENT_CONFIDENCE_THRESHOLD = 0.60 # confidence < this → urgent (even low grades)
MODEL_MIN_CONFIDENCE = float(os.getenv("MODEL_MIN_CONFIDENCE", "0.40"))

# ── Routing ──────────────────────────────────────────────────────────────────
OVERFLOW_THRESHOLD = 10  # max pending cases per doctor before skipping

# ── Doctor-to-doctor transfer timeouts ───────────────────────────────────────
TRANSFER_TIMEOUT_URGENT_MIN = int(os.getenv("TRANSFER_TIMEOUT_URGENT_MIN", "30"))
TRANSFER_TIMEOUT_NORMAL_HOURS = int(os.getenv("TRANSFER_TIMEOUT_NORMAL_HOURS", "24"))
TRANSFER_REASON_TYPES = (
    "second_opinion",
    "specialist_needed",
    "overloaded",
    "unavailable",
)
GEOCODING_BASE_URL = os.getenv("GEOCODING_BASE_URL", "https://nominatim.openstreetmap.org").strip().rstrip("/")
GEOCODING_FALLBACK_URL = os.getenv("GEOCODING_FALLBACK_URL", "https://photon.komoot.io").strip().rstrip("/")
GEOCODING_USER_AGENT = os.getenv(
    "GEOCODING_USER_AGENT",
    "NetraScreen-SIH2/1.0 (https://netrascreen.vercel.app)",
).strip()
GEOCODING_COUNTRY_CODES = os.getenv("GEOCODING_COUNTRY_CODES", "in").strip().lower()

# ── DR grade labels ──────────────────────────────────────────────────────────
GRADE_LABELS = {
    0: "No DR",
    1: "Mild NPDR",
    2: "Moderate NPDR",
    3: "Severe NPDR",
    4: "Proliferative DR",
}
