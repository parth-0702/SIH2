"""
config.py — Netra-Screen backend configuration.
Edit values here to tune behaviour without touching application code.
"""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ── Database ────────────────────────────────────────────────────────────────
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "netra.db"))

# ── Auth ────────────────────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 12

# ── Image upload ─────────────────────────────────────────────────────────────
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = 15 * 1024 * 1024   # 15 MB
ALLOWED_MIME = {"image/jpeg", "image/png", "image/jpg"}
MAX_IMAGE_PIXELS = 20_000_000
QC_MAX_DIMENSION = 1024

# ── Image quality thresholds (tune here) ────────────────────────────────────
BLUR_THRESHOLD = 60.0          # variance of Laplacian; below = too blurry
BRIGHTNESS_MIN = 40.0          # mean pixel intensity; below = too dark
BRIGHTNESS_MAX = 220.0         # mean pixel intensity; above = over-exposed
RETINA_CIRCLE_MIN_RATIO = 0.20 # min ratio of image area that must be lit circle

# ── AI / urgency ────────────────────────────────────────────────────────────
URGENT_GRADE_THRESHOLD = 3         # grade >= this → urgent
URGENT_CONFIDENCE_THRESHOLD = 0.60 # confidence < this → urgent (even low grades)

# ── Routing ──────────────────────────────────────────────────────────────────
OVERFLOW_THRESHOLD = 10  # max pending cases per doctor before skipping

# ── DR grade labels ──────────────────────────────────────────────────────────
GRADE_LABELS = {
    0: "No DR",
    1: "Mild NPDR",
    2: "Moderate NPDR",
    3: "Severe NPDR",
    4: "Proliferative DR",
}
