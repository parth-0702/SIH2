"""Train the EfficientNet-B4 classifier used by inference.py.

Importing this module does not train. A full run requires --confirm and does not
start from application startup. --dry-run checks tensors only and writes no weights.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from datasets import collect


def assign_holdout(records, fraction):
    """Deterministic split. Records that share a patient_id stay together.

    Without patient_id, the group is the image id. That is not patient-level
    separation and must not be reported as one.
    """
    if not 0 < fraction < 1:
        raise ValueError('holdout fraction must be between 0 and 1')
    groups = {}
    for record in records:
        key = record.get('patient_id') or record.get('id') or record['image'].name
        groups.setdefault(str(key), []).append(record)
    train, holdout = [], []
    for key in sorted(groups):
        digest = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        (holdout if digest < fraction else train).extend(groups[key])
    if not train or not holdout:
        raise ValueError('Holdout split left one side empty. Choose another fraction.')
    return train, holdout


def labelled_training_records(name, root=None):
    if name == 'drive':
        raise ValueError('DRIVE is vessel supervision. It cannot train the DR classifier.')
    if name == 'messidor2':
        raise ValueError('Messidor-2 is reserved for external validation. This script will not train on it.')
    if name not in ('aptos2019', 'idrid'):
        raise ValueError(f'Unsupported training dataset: {name}')
    records, info = collect(name, root)
    labelled = [record for record in records if record.get('split') == 'train' and 'grade' in record and record['image'].is_file()]
    if not labelled:
        raise ValueError('No labelled training images. Validate the dataset before training.')
    return labelled, info


def dry_run(name, root=None, limit=1):
    """One real forward and Grad-CAM on randomly initialized weights. Saves nothing."""
    import torch
    from PIL import Image
    from inference import build_classifier, build_transforms, explain
    records, info = labelled_training_records(name, root)
    model = build_classifier().eval()
    transform = build_transforms()
    batch = []
    for record in records[:limit]:
        with Image.open(record['image']) as image:
            batch.append(transform(image.convert('RGB')))
    tensor = torch.stack(batch)
    logits, grade, cam = explain(model, tensor)
    if tuple(logits.shape) != (len(batch), 5) or cam.ndim != 2 or not torch.isfinite(logits).all():
        raise RuntimeError(f'Dry run produced unexpected tensors: logits {tuple(logits.shape)} cam {cam.shape}')
    return {
        'status': 'PASS',
        'images': len(batch),
        'logits': list(logits.shape),
        'gradCam': list(cam.shape),
        'predictedClass': grade,
        'checkpointWritten': False,
        'initialized': 'random',
        'patientIdentifier': info.get('patientIdentifier'),
        'note': 'Random initialization is not a trained checkpoint and is not a clinical prediction.',
    }


def select_device():
    import os
    import torch
    if os.getenv('ML_DEVICE') == 'cpu':
        return torch.device('cpu')
    if torch.cuda.is_available():
        return torch.device('cuda')
    if hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
        return torch.device('mps')
    return torch.device('cpu')


def _fit(records, epochs, batch_size, lr, output, holdout_fraction, resume=False, seed=42):
    import torch
    import random
    import numpy as np
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
    from PIL import Image
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
    from config import CLASS_LABELS
    from evaluate import classification
    from inference import build_classifier, build_transforms
    device = select_device()
    print(f'device: {device}', flush=True)
    if device.type == 'cuda':
        print(f'gpu: {torch.cuda.get_device_name(0)}', flush=True)
    transform = build_transforms()
    holdout = []
    train_records = records
    image_level = not all(record.get('patient_id') for record in records)
    if holdout_fraction is not None:
        train_records, holdout = assign_holdout(records, holdout_fraction)
        if image_level:
            print('WARNING: this holdout is image-level. Public APTOS files do not identify patients, so the same patient may occur on both sides.')

    class Eyes(Dataset):
        def __init__(self, rows):
            self.rows = rows
        def __len__(self):
            return len(self.rows)
        def __getitem__(self, index):
            record = self.rows[index]
            with Image.open(record['image']) as image:
                tensor = transform(image.convert('RGB'))
            return tensor, record['grade']

    counts = [sum(record['grade'] == grade for record in train_records) for grade in CLASS_LABELS]
    weights = torch.tensor([sum(counts) / (len(CLASS_LABELS) * max(count, 1)) for count in counts], dtype=torch.float32, device=device)
    loader = DataLoader(Eyes(train_records), batch_size=batch_size, shuffle=True)
    model = build_classifier().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss(weight=weights)
    output = Path(output)
    partial = output.with_name(output.stem + '.partial.pth')
    history = []
    start_epoch = 0
    if resume and partial.is_file():
        saved = torch.load(partial, map_location=device, weights_only=False)
        if saved.get('counts') != counts or saved.get('epochs') != epochs:
            raise ValueError('Partial checkpoint does not match this dataset split or epoch count. Refusing to resume.')
        model.load_state_dict(saved['model'])
        optimizer.load_state_dict(saved['optimizer'])
        history = saved['history']
        start_epoch = int(saved['epoch'])
        print(f'resumed at epoch {start_epoch}/{epochs} from {partial}', flush=True)
    elif resume:
        print('no partial checkpoint; starting from randomly initialized weights', flush=True)
    model.train()
    for epoch in range(start_epoch, epochs):
        total = 0.0
        seen = 0
        for inputs, target in loader:
            inputs, target = inputs.to(device), target.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(inputs)
            if tuple(logits.shape) != (inputs.shape[0], 5):
                raise RuntimeError('Training forward pass did not return five logits.')
            loss = loss_fn(logits, target)
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * inputs.shape[0]
            seen += inputs.shape[0]
        history.append({'epoch': epoch + 1, 'meanLoss': total / max(seen, 1)})
        print(f'epoch {epoch + 1}/{epochs} meanLoss {history[-1]["meanLoss"]:.4f}', flush=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        torch.save({'model': model.state_dict(), 'optimizer': optimizer.state_dict(), 'epoch': epoch + 1, 'epochs': epochs, 'history': history, 'counts': counts}, partial)
    model.eval()
    holdout_metrics = None
    if holdout:
        scored = []
        with torch.no_grad():
            for record in holdout:
                with Image.open(record['image']) as image:
                    logits = model(transform(image.convert('RGB')).unsqueeze(0).to(device))
                probabilities = torch.softmax(logits, dim=1)[0]
                scored.append({'truth': record['grade'], 'predicted': int(probabilities.argmax()), 'referableProbability': float(sum(probabilities[grade] for grade in (2, 3, 4)))})
        holdout_metrics = classification(scored)
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), output)
    meta = {
        'architecture': 'efficientnet_b4 Dropout(0.4)+Linear(1792, 5)',
        'grades': [CLASS_LABELS[grade] for grade in range(5)],
        'preprocessing': 'Resize 380, ImageNet normalization, no enhancement',
        'classCounts': counts,
        'device': str(device),
        'epochs': epochs,
        'seed': seed,
        'batchSize': batch_size,
        'learningRate': lr,
        'optimizer': 'AdamW',
        'torchVersion': torch.__version__,
        'classWeights': weights.detach().cpu().tolist(),
        'trainIds': [str(r.get('id') or r['image']) for r in train_records],
        'holdoutIds': [str(r.get('id') or r['image']) for r in holdout],
        'reproducibilityLimit': 'Seeds and split membership recorded; bitwise reproducibility and legacy resume RNG state are not guaranteed.',
        'history': history,
        'patientLevelSeparation': not image_level,
        'imageLevelHoldout': bool(holdout) and image_level,
        'holdout': holdout_metrics,
        'clinicallyValidated': False,
        'checkpoint': str(output),
    }
    output.with_suffix('.meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    return meta


def main():
    from config import MODEL_PATH
    parser = argparse.ArgumentParser(description='Train the existing EfficientNet-B4 DR classifier.')
    parser.add_argument('--dataset', choices=['aptos2019', 'idrid', 'drive', 'messidor2'], required=True)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--confirm', action='store_true', help='Required before any checkpoint is written.')
    parser.add_argument('--epochs', type=int, default=5)
    parser.add_argument('--batch-size', type=int, default=4)
    parser.add_argument('--lr', type=float, default=1e-4)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--holdout-fraction', type=float)
    parser.add_argument('--output', type=Path, default=Path(MODEL_PATH))
    parser.add_argument('--overwrite', action='store_true')
    parser.add_argument('--resume-partial', action='store_true', help='Continue a same-split partial checkpoint. A missing partial file still starts from random weights.')
    args = parser.parse_args()
    try:
        if args.dry_run:
            print(json.dumps(dry_run(args.dataset, args.root), indent=2))
            return 0
        if not args.confirm:
            print('Training was not started. Pass --confirm to write a checkpoint, or --dry-run to test tensors only.', file=sys.stderr)
            return 2
        if args.epochs < 1:
            raise ValueError('epochs must be at least 1')
        if args.output.exists() and not args.overwrite:
            raise FileExistsError(f'Refusing to overwrite {args.output}. Pass --overwrite to replace it.')
        records, info = labelled_training_records(args.dataset, args.root)
        print(info.get('patientIdentifier', ''))
        meta = _fit(records, args.epochs, args.batch_size, args.lr, args.output, args.holdout_fraction, resume=args.resume_partial, seed=args.seed)
        print(json.dumps({key: meta[key] for key in ('checkpoint', 'patientLevelSeparation', 'clinicallyValidated', 'classCounts')}, indent=2))
        return 0
    except Exception as exc:
        print(f'NOT TRAINED: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
