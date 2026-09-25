"""Optional local model bridge. Reuses inference/config from the supplied ZIP.
No placeholder predictions: missing weights return 503. Never exposed publicly by default.
"""
import base64
import io
import os
from threading import Lock
from pathlib import Path
import numpy as np
from fastapi import FastAPI, UploadFile, File, HTTPException
from PIL import Image, UnidentifiedImageError
from fastapi.responses import JSONResponse

app = FastAPI(title="RetinaAI optional model service")
inference_lock = Lock()

@app.get('/health')
def health():
    path = Path(os.getenv('MODEL_PATH', str(Path(__file__).parent / 'models' / 'balanced_efficientnet_b4_dr.pth')))
    return {'weightsPresent': path.is_file(), 'validated': False, 'calibrated': False}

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
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, 'Image cannot be decoded')
    try:
        from inference import get_inference_engine
        engine = get_inference_engine()
    except (FileNotFoundError, ImportError, RuntimeError) as exc:
        return JSONResponse(status_code=503, content={'detail': 'Model unavailable; configure compatible trained weights and dependencies.', 'reason': type(exc).__name__})
    import torch
    # Run one forward/backward pass and derive Grad-CAM at the final feature block.
    model = engine.model
    activations = []
    def capture(_module, _inputs, output):
        activations.append(output)
    inference_lock.acquire()
    handle = model.features[-1].register_forward_hook(capture)
    try:
        tensor = engine.transform(Image.open(io.BytesIO(content)).convert('RGB')).unsqueeze(0).to(engine.device)
        model.zero_grad(set_to_none=True)
        logits = model(tensor)
        probabilities = torch.softmax(logits, dim=1)[0]
        grade = int(probabilities.argmax().item())
        gradients = torch.autograd.grad(logits[0, grade], activations[0])[0]
        cam = torch.relu((gradients.mean(dim=(2, 3), keepdim=True) * activations[0]).sum(dim=1))[0]
        cam = cam.detach().cpu().numpy()
        cam = (cam - cam.min()) / max(float(cam.max() - cam.min()), 1e-8)
        heat = Image.fromarray(np.uint8(cam * 255)).resize((380, 380), Image.Resampling.BILINEAR)
        values = np.asarray(heat, dtype=np.float32) / 255
        rgba = np.zeros((380, 380, 4), dtype=np.uint8)
        rgba[..., 0] = 255; rgba[..., 1] = np.uint8(values * 230); rgba[..., 3] = np.uint8(values * 210)
        buffer = io.BytesIO(); Image.fromarray(rgba).save(buffer, format='PNG')
        values = probabilities.detach().cpu().tolist()
        return {'predictedClass': grade, 'classProbabilities': {str(i): p for i, p in enumerate(values)}, 'confidence': max(values), 'referable': grade >= 2, 'attention': 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode(), 'calibrated': False}
    finally:
        handle.remove()
        inference_lock.release()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=5002)
