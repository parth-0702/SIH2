"""
ml_config.py — ML-only settings, independent of the backend config module.
"""

import os
import json
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parents[1]

def project_path(value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_DIR / path

BUNDLED_MODEL = BASE_DIR / "models/robust_efficientnet_b4_dr.pth"
LOCAL_MODEL_SELECTION = BASE_DIR / "models/active-model.txt"


def selected_model_path():
    override = os.getenv("MODEL_PATH")
    if override:
        return project_path(override)
    if LOCAL_MODEL_SELECTION.is_file():
        return project_path(LOCAL_MODEL_SELECTION.read_text(encoding="utf-8").strip())
    return BUNDLED_MODEL


MODEL_PATH = str(selected_model_path())
DATA_ROOT = project_path(os.getenv("DATA_ROOT", "data"))
# Optional trusted TorchScript segmentation models; contract in README.md.
VESSEL_MODEL_PATH = project_path(os.getenv("VESSEL_MODEL_PATH", "services/ml/models/vessel_segmentation/model.ts"))
LESION_MODEL_PATH = project_path(os.getenv("LESION_MODEL_PATH", "services/ml/models/lesion_detection/idrid.ts"))

# Service Config. Render injects PORT and requires services to listen on
# 0.0.0.0. Local development keeps the loopback-only default.
HOST = os.getenv("ML_HOST", "0.0.0.0" if os.getenv("RENDER") else "127.0.0.1")
PORT = int(os.getenv("PORT") or os.getenv("ML_PORT", "5002"))

# Preprocessing Constants (matching training pipeline)
IMAGE_SIZE = (380, 380)
NORMALIZE_MEAN = [0.485, 0.456, 0.406]
NORMALIZE_STD = [0.229, 0.224, 0.225]

# Class Mappings
CLASS_LABELS = dict(enumerate(json.loads((PROJECT_DIR / 'shared' / 'dr-grades.json').read_text(encoding='utf-8'))))

# Referable DR Definition (Classes 2, 3, 4 require ophthalmologist referral)
REFERABLE_CLASSES = {2, 3, 4}

# Allowed image MIME types
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB
