"""Local API contract and bundled robust-checkpoint regression checks."""
import os
import sys
from pathlib import Path
ml_dir = Path(__file__).resolve().parents[1] / 'services' / 'ml'
sys.path.insert(0, str(ml_dir))
os.environ['MODEL_PATH'] = str(ml_dir / 'models' / 'robust_efficientnet_b4_dr.pth')
from fastapi.testclient import TestClient
from app import app
client = TestClient(app)
assert client.get('/health').status_code == 200
assert client.post('/predict', files={'file': ('bad.txt', b'text', 'text/plain')}).status_code == 415
assert client.post('/predict', files={'file': ('bad.png', b'bad', 'image/png')}).status_code == 422
image = (Path(__file__).parents[1] / 'docs' / 'audit-assets' / 'non_referable-original.png').read_bytes()
response = client.post('/predict', files={'file': ('retina.png', image, 'image/png')})
assert response.status_code == 200, response.text
prediction = response.json()
assert prediction['predictedClass'] == 0, prediction
assert prediction['checkpointSha256'] == '70c4d541af43cd1f5ad2273abf557b5cea965b43ae0ddd934d97516f98e69e18', prediction
assert prediction['attentionMethod'] == 'retina_bounded_gradcam_v2' and prediction['attention'].startswith('data:image/png;base64,'), prediction
assert prediction['lesionAwareGrading'] is False and prediction['lesionModelVersion'] is None, prediction
print('PASS: health, input rejection, robust checkpoint identity, class mapping, and Grad-CAM')
