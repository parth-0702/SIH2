"""Optional local model bridge. Reuses inference/config from the supplied ZIP.
No placeholder predictions: missing weights return 503. Never exposed publicly by default.
"""
import base64
import io
import os

# Conservative local defaults for predictable CPU inference. Explicit host
# environment variables still take precedence in deployed environments.
os.environ.setdefault("ML_DEVICE", "cpu")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MALLOC_ARENA_MAX", "2")

from threading import Lock
from pathlib import Path
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException
from PIL import Image, UnidentifiedImageError
from fastapi.responses import JSONResponse
from gradcam import explain_visible
from quality import assess
from ml_config import MODEL_PATH, HOST, PORT

@asynccontextmanager
async def lifespan(_app):
    # Load once before accepting requests. Missing optional weights still permit QC.
    if Path(MODEL_PATH).is_file():
        try:
            from inference import get_inference_engine
            get_inference_engine()
        except (OSError, ImportError, RuntimeError, ValueError, KeyError) as exc:
            logging.warning("Model unavailable at startup (%s)", type(exc).__name__)
    yield


app = FastAPI(title="RetinaAI optional model service", lifespan=lifespan)
inference_lock = Lock()

@app.get('/health')
def health():
    path = Path(MODEL_PATH)
    import sys
    engine = getattr(sys.modules.get("inference"), "engine", None)
    return {
        'calibrationLoaded': engine is not None,
        'weightsPresent': path.is_file(),
        'validated': False,
        'calibrated': bool(engine and engine.calibration),
        'attentionMethod': 'retina_bounded_gradcam_v2',
        'lesionAwareGrading': False,
        'lesionAwareReason': 'No versioned fused lesion-grading checkpoint and held-out comparison are installed.',
    }

@app.post('/predict')
def predict(file: UploadFile = File(...)):
    if file.content_type not in ('image/jpeg', 'image/png', 'image/webp'):
        raise HTTPException(415, 'Expected JPEG, PNG or WebP')
    content = file.file.read(15 * 1024 * 1024 + 1)
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(413, 'Image exceeds 15 MB')
    try:
        with Image.open(io.BytesIO(content)) as source:
            if source.width * source.height > 25_000_000:
                raise HTTPException(413, 'Image exceeds 25 megapixels')
            source.verify()
        with Image.open(io.BytesIO(content)) as source:
            source_rgb = source.convert('RGB')
            quality = assess(source_rgb)
            if quality['status'] == 'UNGRADABLE':
                raise HTTPException(422, {
                    'code': 'not_retinal_or_ungradable',
                    'message': 'Only clear retinal fundus-camera photographs can be analysed.',
                    'quality': quality,
                })
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, 'Image cannot be decoded')
    try:
        from inference import get_inference_engine
        with inference_lock:
            engine = get_inference_engine()
    except (OSError, ImportError, RuntimeError, ValueError, KeyError) as exc:
        return JSONResponse(status_code=503, content={'detail': 'Model unavailable; configure compatible trained weights and dependencies.', 'reason': type(exc).__name__})
    # Keep Grad-CAM hooks isolated, including any earlier-layer retry.
    model = engine.model
    inference_lock.acquire()
    try:
        with Image.open(io.BytesIO(content)) as source:
            source_rgb = source.convert('RGB')
            tensor = engine.transform(source_rgb).unsqueeze(0).to(engine.device)
        logits, grade, overlay, layer = explain_visible(model, tensor, source_rgb)
        prediction = engine.score_logits(logits)
        if prediction["predictedClass"] != grade:
            raise ValueError("Grad-CAM and prediction disagree")
        buffer = io.BytesIO()
        overlay.save(buffer, format='PNG')
        return {**prediction, 'attention': 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode(),
                'attentionMethod': 'retina_bounded_gradcam_v2', 'attentionLayer': layer, 'lesionAwareGrading': False,
                'lesionModelVersion': None}
    except (ValueError, RuntimeError) as exc:
        return JSONResponse(status_code=503, content={"detail": "Model output unavailable", "reason": str(exc)})
    finally:
        inference_lock.release()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)
