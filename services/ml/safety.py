"""Research artifact identity and numerical contracts; no application policy."""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def finite(value, name='output', shape=None, probability=False, normalized=False):
    """Accept numpy arrays or torch tensors; return the original object."""
    array = value.detach().cpu().numpy() if hasattr(value, 'detach') else np.asarray(value)
    if array.size == 0 or not np.issubdtype(array.dtype, np.number) and array.dtype != np.bool_:
        raise ValueError(f'{name} must be a non-empty numerical output')
    if shape is not None and (array.ndim != len(shape) or any(want is not None and got != want for got, want in zip(array.shape, shape))):
        raise ValueError(f'{name} has shape {array.shape}; expected {shape}')
    if not np.isfinite(array).all():
        raise ValueError(f'{name} contains NaN or infinity')
    if probability and ((array < 0).any() or (array > 1).any()):
        raise ValueError(f'{name} must be in [0, 1]')
    if normalized and (array.ndim == 0 or not np.allclose(array.sum(axis=-1), 1, atol=1e-6, rtol=1e-6)):
        raise ValueError(f'{name} probabilities must sum to one')
    return value


def dataset_identity(records, name):
    """Exact recorded membership plus bytes; paths are deliberately strict."""
    if not records:
        raise ValueError('Dataset is empty')
    samples = []
    for record in records:
        item = {key: record.get(key) for key in ('id', 'grade', 'split', 'patient_id')}
        item['files'] = {key: {'path': str(Path(value).resolve()), 'sha256': sha256_file(value)}
                         for key, value in record.items() if key == 'image' or key.endswith('_mask')}
        samples.append(item)
    samples.sort(key=lambda item: json.dumps(item, sort_keys=True))
    payload = {'dataset': name, 'samples': samples}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {**payload, 'sha256': digest, 'patientIdentifiersComplete': all(bool(r.get('patient_id')) for r in records),
            'sampleIdentifiersComplete': all(bool(r.get('id')) for r in records),
            'limitation': 'Hashes identify supplied files and metadata, not correct labels or true patient identity.'}


def resume_contract(records, holdout, dataset, epochs, batch_size, lr, seed):
    # Prefer ML CLASS_LABELS; fall back when a different config module (backend GRADE_LABELS)
    # was already imported as "config" during unittest discovery.
    try:
        from config import CLASS_LABELS, IMAGE_SIZE, NORMALIZE_MEAN, NORMALIZE_STD
    except ImportError:
        from config import GRADE_LABELS as CLASS_LABELS
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location(
            "netrascreen_ml_config",
            Path(__file__).resolve().parent / "config.py",
        )
        ml_config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ml_config)
        IMAGE_SIZE = ml_config.IMAGE_SIZE
        NORMALIZE_MEAN = ml_config.NORMALIZE_MEAN
        NORMALIZE_STD = ml_config.NORMALIZE_STD
        CLASS_LABELS = getattr(ml_config, "CLASS_LABELS", CLASS_LABELS)
    return {'schema': 1, 'trainingData': dataset_identity(records, dataset),
            'holdoutData': dataset_identity(holdout, dataset) if holdout else None,
            'classes': list(CLASS_LABELS.values()), 'model': 'efficientnet_b4:dropout=0.4:outputs=5',
            'preprocessing': {'size': list(IMAGE_SIZE), 'mean': NORMALIZE_MEAN, 'std': NORMALIZE_STD},
            'training': {'epochs': epochs, 'batchSize': batch_size, 'learningRate': lr, 'seed': seed, 'optimizer': 'AdamW'}}


def validate_resume(saved, expected):
    if not isinstance(saved, dict):
        raise ValueError('Resume checkpoint must contain a metadata dictionary; start a new run')
    recorded = saved.get('contract')
    if not isinstance(recorded, dict) or recorded != expected:
        keys = sorted(k for k in expected if not isinstance(recorded, dict) or recorded.get(k) != expected[k])
        raise ValueError('Incompatible or legacy resume checkpoint (' + ', '.join(keys) + '). Restore the exact data/configuration or start a new run.')
    epoch = saved.get('epoch')
    if type(epoch) is not int or not 0 < epoch < expected['training']['epochs']:
        raise ValueError('Resume epoch must be an unfinished epoch within this run')
    if not all(k in saved for k in ('model', 'optimizer', 'history', 'rngState')):
        raise ValueError('Resume checkpoint lacks model, optimizer, history or RNG state; start a new run')


def new_run(root, prefix='run'):
    path = Path(root) / (prefix + '-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:8])
    path.mkdir(parents=True, exist_ok=False)
    return path


def save_checkpoint(value, path):
    """Exclusive creation: existing checkpoints are never overwritten."""
    import torch
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        torch.save(value, stream)


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
