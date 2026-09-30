"""
model_service.py — Single public interface for DR prediction.

PUBLIC API:
    predict(image_input: bytes | str | Path) -> {
        "grade":         int,    # 0-4
        "confidence":    float,  # 0.0-1.0
        "heatmap_bytes": bytes,  # PNG bytes for GridFS storage
    }

PLACEHOLDER MODEL - NOT A REAL PREDICTION.
Returns deterministic dummy output and an illustrative heatmap.
Startup prints "USING PLACEHOLDER MODEL".
A trained model requires a separately implemented and evaluated replacement.
"""
import io
import os
import sys
import hashlib
import numpy as np
from pathlib import Path
from typing import Union
from PIL import Image

MODEL_PATH = os.getenv("MODEL_PATH", str(Path(__file__).parent / "models" / "efficientnet_b0_dr.pth"))


def _placeholder_predict(image_input: Union[bytes, str, Path]) -> dict:
    """
    Deterministic dummy that derives grade from image content hash so each
    case gets a consistent result. Generates an illustrative gradient heatmap PNG.
    """
    if isinstance(image_input, bytes):
        raw_bytes = image_input
    else:
        raw_bytes = Path(image_input).read_bytes()

    h = hashlib.sha256(raw_bytes).hexdigest()
    grade = int(h[0], 16) % 5          # 0-4, deterministic per image
    confidence = 0.55 + (int(h[1], 16) / 15) * 0.40  # 0.55-0.95

    # Generate a fake radial gradient heatmap
    size = 224
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    cx = float(int(h[2], 16)) / 15 * 0.6 - 0.3
    cy = float(int(h[3], 16)) / 15 * 0.6 - 0.3
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    heat = np.clip(1.0 - dist / dist.max(), 0, 1) ** 2
    heat = (heat * 255).astype(np.uint8)

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0] = heat               # red channel
    rgba[..., 1] = (heat * 0.4).astype(np.uint8)
    rgba[..., 3] = (heat * 0.78).astype(np.uint8)  # alpha

    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG")
    heatmap_bytes = buf.getvalue()

    return {
        "grade": grade,
        "confidence": round(confidence, 4),
        "heatmap_bytes": heatmap_bytes,
    }


def predict(image_input: Union[bytes, str, Path]) -> dict:
    """
    predict(image_input) -> {"grade": int, "confidence": float, "heatmap_bytes": bytes}
    Replace the placeholder only after implementing and evaluating a trained model.
    """
    return _placeholder_predict(image_input)


# ── Startup notice ────────────────────────────────────────────────────────────
print("=" * 60, file=sys.stderr)
print("  NETRA-SCREEN: USING PLACEHOLDER MODEL", file=sys.stderr)
print("  AI grades are DUMMY values — not real predictions.", file=sys.stderr)
print(f"  Expected model path: {MODEL_PATH}", file=sys.stderr)
print("  See model_service.py to plug in trained weights.", file=sys.stderr)
print("=" * 60, file=sys.stderr)
