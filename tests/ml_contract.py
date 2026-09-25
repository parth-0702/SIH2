"""Local API contract checks without model weights."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services' / 'ml'))
from fastapi.testclient import TestClient
from app import app
client = TestClient(app)
assert client.get('/health').status_code == 200
assert client.post('/predict', files={'file': ('bad.txt', b'text', 'text/plain')}).status_code == 415
assert client.post('/predict', files={'file': ('bad.png', b'bad', 'image/png')}).status_code == 422
image = (Path(__file__).parent / 'fixtures' / 'non-fundus.png').read_bytes()
response = client.post('/predict', files={'file': ('test.png', image, 'image/png')})
assert response.status_code == 503, response.text
print('PASS: health, MIME rejection, corrupt-image rejection, missing-model response')
