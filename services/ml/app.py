"""Optional local model bridge. Reuses inference/config from the supplied ZIP.
No placeholder predictions: missing weights return 503. Never exposed publicly by default.
"""
import base64
import io
import pickle
import importlib.util
from contextlib import asynccontextmanager
from threading import Lock
from pathlib import Path
import numpy as np
from fastapi import FastAPI, UploadFile, File, HTTPException
from PIL import Image, UnidentifiedImageError
from fastapi.responses import JSONResponse
from config import MODEL_PATH, CLASS_LABELS, REFERABLE_CLASSES, HOST, PORT
from anatomy import describe
from datasets import presence
from quality import assess, enhance
from structures import analyze

def asset_lines(assets):
    return [
        f'APTOS: {assets["aptos"]}',
        f'DR MODEL: {assets["drModel"]}',
        f'VESSEL MODEL: {assets["vesselModel"]}',
        f'LESION MODEL: {assets["lesionModel"]}',
    ]

@asynccontextmanager
async def lifespan(_app):
    for line in asset_lines(presence()):
        print(line, flush=True)
    yield

app = FastAPI(title="RetinaAI optional model service", lifespan=lifespan)
inference_lock = Lock()

def review_context(probabilities, quality):
    """Engineering flags only; never a clinical clearance or tuned threshold."""
    reasons = ['Uncalibrated model output requires human review.']
    if quality['status'] == 'BORDERLINE':
        reasons.append('Borderline image quality; review adequacy before interpreting the grade.')
    grade = int(np.argmax(probabilities))
    if grade < 2 and sum(probabilities[2:]) > sum(probabilities[:2]):
        reasons.append('Non-referable argmax grade conflicts with greater total probability in grades 2–4.')
    entropy = -sum(p * np.log(p) for p in probabilities if p > 0) / np.log(5)
    return {'reviewRequired': True, 'screeningClearance': False, 'reviewReasons': reasons, 'normalizedEntropy': float(entropy), 'uncertaintyThresholdValidated': False}

@app.get('/health')
def health():
    path = Path(MODEL_PATH)
    missing = [m for m in ('torch', 'torchvision') if importlib.util.find_spec(m) is None]
    assets = presence()
    return {'weightsPresent': path.is_file(), 'modelPath': str(path), 'status': 'MISSING' if not path.is_file() else 'DEPENDENCIES_MISSING' if missing else 'NOT_VERIFIED', 'missingDependencies': missing, 'validated': False, 'calibrated': False, 'classLabels': CLASS_LABELS, 'assets': assets, 'readiness': 'Run validate.py model --sample <image> to verify loading and inference. Asset flags mean files were found, not that a checkpoint loaded.'}

def read_image(file):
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
            image = source.convert('RGB')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, 'Image cannot be decoded')
    return image

@app.post('/enhance')
def enhance_image(file: UploadFile = File(...)):
    image = read_image(file)
    initial = assess(image)
    if initial['status'] == 'UNGRADABLE':
        return JSONResponse(status_code=422, content={'detail': 'Recapture required. ' + ' '.join(initial['feedback'])})
    enhanced = enhance(image)
    buffer = io.BytesIO(); enhanced.save(buffer, format='PNG')
    return {'enhanced': 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode(), 'imageQuality': assess(enhanced), 'originalQuality': initial}

@app.post('/predict')
def predict(file: UploadFile = File(...)):
    image = read_image(file)
    quality = assess(image)
    if quality['status'] == 'UNGRADABLE':
        return JSONResponse(status_code=422, content={'detail': 'Recapture required. ' + ' '.join(quality['feedback']), 'processingStatus': 'recapture', 'imageQuality': quality})
    try:
        from inference import get_inference_engine
        with inference_lock:
            engine = get_inference_engine()
    except (FileNotFoundError, ImportError, RuntimeError, ValueError, OSError, EOFError, pickle.UnpicklingError, KeyError, TypeError) as exc:
        return JSONResponse(status_code=503, content={'detail': f'Model unavailable. Supply a compatible EfficientNet-B4 checkpoint at {MODEL_PATH}.', 'reason': type(exc).__name__})
    import torch
    from inference import explain
    model = engine.model
    inference_lock.acquire()
    try:
        tensor = engine.transform(image).unsqueeze(0).to(engine.device)
        try:
            logits, grade, cam = explain(model, tensor)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(503, str(exc)) from exc
        probabilities = torch.softmax(logits, dim=1)[0]
        heat = Image.fromarray(np.uint8(cam * 255)).resize((380, 380), Image.Resampling.BILINEAR)
        values = np.asarray(heat, dtype=np.float32) / 255
        rgba = np.zeros((380, 380, 4), dtype=np.uint8)
        rgba[..., 0] = 255; rgba[..., 1] = np.uint8(values * 230); rgba[..., 3] = np.uint8(values * 210)
        buffer = io.BytesIO(); Image.fromarray(rgba).save(buffer, format='PNG')
        values = probabilities.detach().cpu().tolist()
        attention = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
        referable_probability = float(sum(values[index] for index in REFERABLE_CLASSES))
        review = review_context(values, quality)
        return {**review, 'predictedClass': grade, 'predictedLabel': CLASS_LABELS[grade], 'classProbabilities': {str(i): p for i, p in enumerate(values)}, 'confidence': max(values), 'referable': grade in REFERABLE_CLASSES, 'referableProbability': referable_probability, 'attention': attention, 'calibrated': False, 'modelVersion': engine.model_version, 'imageQuality': quality, 'processingStatus': 'awaiting_review', 'vessels': analyze(image, 'vessels'), 'lesions': analyze(image, 'lesions'), 'landmarks': describe(image), 'explainability': {'method': 'Grad-CAM', 'targetClass': grade, 'score': max(values), 'layer': 'features[-1]', 'attention': attention}, 'disclaimer': 'AI screening aid; requires clinician review. Confidence is the maximum class probability and has not been clinically calibrated.'}
    finally:
        inference_lock.release()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)
