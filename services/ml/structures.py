"""Optional TorchScript mask boundary. No lesion count or anatomical guesses."""
import base64
import io
from functools import lru_cache
import numpy as np
from PIL import Image
from config import VESSEL_MODEL_PATH, LESION_MODEL_PATH

@lru_cache(maxsize=4)
def load(path, modified):
    import torch
    return torch.jit.load(str(path), map_location='cpu').eval()

def analyze(image, kind):
    path = VESSEL_MODEL_PATH if kind == 'vessels' else LESION_MODEL_PATH
    labels = ['vessels'] if kind == 'vessels' else ['microaneurysms', 'hemorrhages', 'exudates', 'softExudates']
    if not path.is_file():
        unavailable = 'Vessel model unavailable' if kind == 'vessels' else 'Lesion model unavailable'
        return {'status': 'not_installed', 'message': f'{unavailable}. Place a compatible TorchScript module at: {path}', 'path': str(path)}
    try:
        import torch
        tensor = torch.from_numpy(np.asarray(image.resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32).copy()).permute(2, 0, 1).unsqueeze(0) / 255
        with torch.no_grad():
            output = load(path, path.stat().st_mtime_ns)(tensor)
        if not isinstance(output, torch.Tensor) or tuple(output.shape) != (1, len(labels), 512, 512):
            raise ValueError('Expected probability tensor [1, channels, 512, 512]')
        if not torch.isfinite(output).all() or output.min() < 0 or output.max() > 1:
            raise ValueError('Mask probabilities must be finite and in [0, 1]')
        masks = {}
        positive = 0
        for label, plane in zip(labels, output[0]):
            binary = np.uint8(plane.numpy() >= .5) * 255
            positive += int(binary.any())
            mask = Image.fromarray(binary).resize(image.size, Image.Resampling.NEAREST)
            buffer = io.BytesIO(); mask.save(buffer, format='PNG')
            masks[label] = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
        note = 'No mask pixels exceeded 0.5. That is not a confirmed absence of lesions.' if positive == 0 and kind != 'vessels' else None
        return {'status': 'available', 'masks': masks, 'modelVersion': f'{path.name}:{path.stat().st_mtime_ns}', 'threshold': .5, 'validated': False, **({'message': note} if note else {})}
    except Exception as exc:
        return {'status': 'error', 'message': f'{kind} model failed: {exc}', 'path': str(path)}
