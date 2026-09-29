"""Optic-disc mask and disc/fovea coordinates from trained IDRiD modules.

Missing weights return not_installed. Coordinates are normalized to the image.
"""
import base64
import io
from pathlib import Path
import numpy as np
from PIL import Image

MODELS = Path(__file__).resolve().parent / 'models'


def _png(mask):
    buffer = io.BytesIO()
    Image.fromarray(mask).save(buffer, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()


def describe(image):
    disc_path = MODELS / 'optic_disc' / 'model.ts'
    point_path = MODELS / 'localization' / 'model.ts'
    if not disc_path.is_file() and not point_path.is_file():
        return {'status': 'not_installed', 'message': 'Optic disc and fovea models are not installed.'}
    try:
        import torch
        result = {'status': 'available', 'validated': False}
        if disc_path.is_file():
            tensor = torch.from_numpy(np.asarray(image.resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32).copy()).permute(2, 0, 1).unsqueeze(0) / 255
            with torch.no_grad():
                output = torch.jit.load(str(disc_path), map_location='cpu').eval()(tensor)
            if tuple(output.shape) != (1, 1, 512, 512):
                raise ValueError(f'Optic disc model returned {tuple(output.shape)}')
            if not torch.isfinite(output).all() or output.min() < 0 or output.max() > 1:
                raise ValueError('Optic disc probabilities must be finite and in [0, 1].')
            mask = Image.fromarray(np.uint8(output[0, 0].numpy() >= .5) * 255).resize(image.size, Image.Resampling.NEAREST)
            result['opticDiscMask'] = _png(np.asarray(mask))
            result['opticDiscModel'] = disc_path.name
        if point_path.is_file():
            tensor = torch.from_numpy(np.asarray(image.resize((128, 128), Image.Resampling.BILINEAR), dtype=np.float32).copy()).permute(2, 0, 1).unsqueeze(0) / 255
            with torch.no_grad():
                output = torch.jit.load(str(point_path), map_location='cpu').eval()(tensor)[0]
            values = output.tolist()
            if len(values) != 4 or any(not np.isfinite(value) or value < 0 or value > 1 for value in values):
                raise ValueError('Landmark model must return four normalized coordinates.')
            result['opticDisc'] = {'x': values[0], 'y': values[1]}
            result['fovea'] = {'x': values[2], 'y': values[3]}
            result['landmarkModel'] = point_path.name
            result['message'] = 'Disc and fovea coordinates are model estimates from IDRiD localization training, not clinical measurements.'
        return result
    except Exception as exc:
        return {'status': 'error', 'message': f'Anatomy model failed: {exc}'}
