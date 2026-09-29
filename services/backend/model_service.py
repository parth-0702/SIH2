"""
model_service.py — Single public interface for DR prediction.

PUBLIC API (the only thing the rest of the app may call):

    predict(image_path: str) -> {
        "grade":        int,    # 0-4
        "confidence":   float,  # 0.0-1.0
        "heatmap_path": str,    # absolute path to heatmap PNG
    }

PLACEHOLDER MODEL - NOT A REAL PREDICTION.
Returns deterministic dummy output and an illustrative heatmap.
Startup prints "USING PLACEHOLDER MODEL".
A trained model requires a separately implemented and evaluated replacement.
"""
import os
import sys
import hashlib
import numpy as np
from pathlib import Path
from PIL import Image
from config import UPLOAD_DIR

# ── Config ───────────────────────────────────────────────────────────────────
MODEL_PATH = os.getenv("MODEL_PATH", str(Path(__file__).parent / "models" / "efficientnet_b0_dr.pth"))
HEATMAP_DIR = UPLOAD_DIR / "heatmaps"
HEATMAP_DIR.mkdir(parents=True, exist_ok=True)


# ── Placeholder implementation ───────────────────────────────────────────────
def _placeholder_predict(image_path: str) -> dict:
    """
    Deterministic dummy that derives grade from image content hash so each
    case gets a consistent result. Generates a gradient heatmap PNG.
    """
    h = hashlib.sha256(Path(image_path).read_bytes()).hexdigest()
    grade = int(h[0], 16) % 5          # 0-4, deterministic per image
    confidence = 0.55 + (int(h[1], 16) / 15) * 0.40  # 0.55-0.95

    # Generate a fake radial gradient heatmap
    size = 224
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    # Vary the illustrative gradient; this does not locate a lesion
    cx = float(int(h[2], 16)) / 15 * 0.6 - 0.3
    cy = float(int(h[3], 16)) / 15 * 0.6 - 0.3
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    heat = np.clip(1.0 - dist / dist.max(), 0, 1) ** 2
    heat = (heat * 255).astype(np.uint8)

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0] = heat               # red channel
    rgba[..., 1] = (heat * 0.4).astype(np.uint8)
    rgba[..., 3] = (heat * 0.78).astype(np.uint8)  # alpha

    heatmap_path = HEATMAP_DIR / f"hm_{Path(image_path).stem}.png"
    Image.fromarray(rgba, "RGBA").save(str(heatmap_path))

    return {
        "grade": grade,
        "confidence": round(confidence, 4),
        "heatmap_path": str(heatmap_path),
    }


# ── Public entry point ───────────────────────────────────────────────────────
def predict(image_path: str) -> dict:
    """
    predict(image_path) -> {"grade": int, "confidence": float, "heatmap_path": str}

    Replace the placeholder only after implementing and evaluating a trained model.
    """
    return _placeholder_predict(image_path)


# ── Startup notice ────────────────────────────────────────────────────────────
print("=" * 60, file=sys.stderr)
print("  NETRA-SCREEN: USING PLACEHOLDER MODEL", file=sys.stderr)
print("  AI grades are DUMMY values — not real predictions.", file=sys.stderr)
print(f"  Expected model path: {MODEL_PATH}", file=sys.stderr)
print("  See model_service.py to plug in trained weights.", file=sys.stderr)
print("=" * 60, file=sys.stderr)
