"""Optional TorchScript mask boundary. No lesion count or anatomical guesses."""
import base64
import io
from functools import lru_cache
import numpy as np
from PIL import Image
from ml_config import VESSEL_MODEL_PATH, LESION_MODEL_PATH
from safety import finite, sha256_file

@lru_cache(maxsize=4)
def load(path, modified):
    import torch
    return torch.jit.load(str(path), map_location='cpu').eval()

def analyze(image, kind):
    if kind not in ('vessels', 'lesions'):
        raise ValueError('Expected vessels or lesions')
    path = VESSEL_MODEL_PATH if kind == 'vessels' else LESION_MODEL_PATH
    labels = ['vessels'] if kind == 'vessels' else ['microaneurysms', 'hemorrhages', 'exudates', 'softExudates']
    if not path.is_file():
        unavailable = 'Vessel model unavailable' if kind == 'vessels' else 'Lesion model unavailable'
        return {'status': 'not_installed', 'message': f'{unavailable}. Place a compatible TorchScript module at: {path}', 'path': str(path)}
    try:
        import torch
        tensor = torch.from_numpy(np.asarray(image.resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32).copy()).permute(2, 0, 1).unsqueeze(0) / 255
        with torch.no_grad():
            checkpoint_hash = sha256_file(path)
            output = load(path, checkpoint_hash)(tensor)
            if sha256_file(path) != checkpoint_hash:
                raise RuntimeError('Checkpoint changed during inference')
        finite(output, 'mask probabilities', shape=(1, len(labels), 512, 512), probability=True)
        masks = {}
        positive = 0
        for label, plane in zip(labels, output[0]):
            binary = np.uint8(plane.numpy() >= .5) * 255
            positive += int(binary.any())
            mask = Image.fromarray(binary).resize(image.size, Image.Resampling.NEAREST)
            buffer = io.BytesIO(); mask.save(buffer, format='PNG')
            masks[label] = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
        note = 'No mask pixels exceeded 0.5. That is not a confirmed absence of lesions.' if positive == 0 and kind != 'vessels' else None
        return {'status': 'available', 'masks': masks, 'modelVersion': checkpoint_hash, 'threshold': .5, 'validated': False, **({'message': note} if note else {})}
    except Exception as exc:
        return {'status': 'error', 'message': f'{kind} model failed: {exc}', 'path': str(path)}
