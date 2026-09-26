"""Local API contract checks without model weights."""
import sys
import io
from unittest.mock import patch
import numpy as np
from PIL import Image
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services' / 'ml'))
from fastapi.testclient import TestClient
from app import app
client = TestClient(app)
health = client.get('/health')
assert health.status_code == 200
assets = health.json()['assets']
assert assets.keys() == {'aptos', 'drModel', 'vesselModel', 'lesionModel'}
assert set(assets.values()) <= {'AVAILABLE', 'MISSING'}
assert client.post('/predict', files={'file': ('bad.txt', b'text', 'text/plain')}).status_code == 415
assert client.post('/predict', files={'file': ('bad.png', b'bad', 'image/png')}).status_code == 422
def encoded(array):
    stream = io.BytesIO(); Image.fromarray(array).save(stream, format='PNG')
    return stream.getvalue()
dark = encoded(np.zeros((256, 256, 3), dtype=np.uint8))
response = client.post('/predict', files={'file': ('dark.png', dark, 'image/png')})
assert response.status_code == 422, response.text
assert response.json()['processingStatus'] == 'recapture'
assert 'predictedClass' not in response.json()
# Synthetic texture exercises the gate only; no clinical prediction is asserted.
grid = np.indices((256, 256)).sum(axis=0) % 2
image = encoded(np.stack([150 + grid * 50, 65 + grid * 40, 35 + grid * 20], axis=-1).astype(np.uint8))
with patch.dict(sys.modules, {'inference': None}):
    response = client.post('/predict', files={'file': ('test.png', image, 'image/png')})
assert response.status_code == 503, response.text
assert 'predictedClass' not in response.json()
print('PASS: health, MIME rejection, corrupt-image rejection, recapture, missing-model response')
response = client.post('/enhance', files={'file': ('dark.png', dark, 'image/png')})
assert response.status_code == 422
response = client.post('/enhance', files={'file': ('test.png', image, 'image/png')})
assert response.status_code == 200, response.text
assert response.json()['enhanced'].startswith('data:image/png;base64,')
assert response.json()['imageQuality']['status'] in ('GOOD', 'BORDERLINE', 'UNGRADABLE')
print('PASS: enhancement computes image and rechecks quality; ungradable source rejected')
