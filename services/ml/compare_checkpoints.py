"""Compare two EfficientNet-B4 checkpoints on the robust-run held-out test split.

Does not train. Does not overwrite models. Uses inference preprocessing.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from inference import build_classifier, build_transforms
from safety import sha256_file
from train_robust import metrics


def resolve_test_rows(run_json, data_root):
    payload = json.loads(Path(run_json).read_text(encoding='utf-8'))
    rows = payload['contract']['splits']['test']
    images = {path.stem: path for path in Path(data_root).joinpath('train_images').glob('*.png')}
    resolved = []
    for row in rows:
        path = images.get(row['id'])
        if path is None:
            raise FileNotFoundError(f"Test image id not found in train_images: {row['id']}")
        digest = sha256_file(path)
        if digest != row['sha256']:
            raise ValueError(f"SHA-256 mismatch for {row['id']}: file changed since the robust split")
        resolved.append({'id': row['id'], 'grade': int(row['grade']), 'image': path, 'sha256': digest})
    return resolved, payload


def score_checkpoint(checkpoint, rows, device, referable_threshold=0.5):
    import torch
    model = build_classifier()
    state = torch.load(checkpoint, map_location=device, weights_only=True)
    missing, unexpected = model.load_state_dict(state, strict=True)
    if missing or unexpected:
        raise RuntimeError(f'Checkpoint mismatch missing={missing} unexpected={unexpected}')
    model.to(device).eval()
    params = torch.nn.utils.parameters_to_vector(model.parameters())
    if not torch.isfinite(params).all():
        raise ValueError(f'Non-finite parameters in {checkpoint}')
    transform = build_transforms()
    truth, probabilities = [], []
    with torch.no_grad():
        for row in rows:
            with Image.open(row['image']) as image:
                tensor = transform(image.convert('RGB')).unsqueeze(0).to(device)
            logits = model(tensor)
            if tuple(logits.shape) != (1, 5) or not torch.isfinite(logits).all():
                raise ValueError(f'Bad logits for {row["id"]}')
            probs = torch.softmax(logits, dim=1)[0].cpu().numpy()
            if abs(float(probs.sum()) - 1) > 1e-5:
                raise ValueError(f'Probabilities do not sum to 1 for {row["id"]}')
            truth.append(row['grade'])
            probabilities.append(probs.tolist())
    result = metrics(truth, probabilities, referable_threshold=referable_threshold)
    result['checkpoint'] = str(checkpoint)
    result['checkpointSha256'] = sha256_file(checkpoint)
    result['parameterCount'] = int(params.numel())
    result['finiteParameters'] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-json', type=Path, required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--old', type=Path, required=True)
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--referable-threshold', type=float, default=0.5)
    args = parser.parse_args()
    import torch
    from train import select_device
    device = select_device()
    rows, run = resolve_test_rows(args.run_json, args.data_root)
    print(f'device: {device}; test images: {len(rows)}', flush=True)
    old = score_checkpoint(args.old, rows, device, args.referable_threshold)
    new = score_checkpoint(args.new, rows, device, args.referable_threshold)
    report = {
        'purpose': 'Fair comparison of deployed vs robust checkpoint on the robust-run held-out test split only.',
        'patientLevelIndependence': 'Patient-level independence cannot be verified for this dataset.',
        'clinicallyValidated': False,
        'testImages': len(rows),
        'referableThreshold': args.referable_threshold,
        'referableRule': 'P(grade 2)+P(grade 3)+P(grade 4) >= threshold',
        'splitSource': str(args.run_json),
        'device': str(device),
        'oldModel': old,
        'newModel': new,
        'delta': {
            'accuracy': new['accuracy'] - old['accuracy'],
            'macroF1': new['macroF1'] - old['macroF1'],
            'qwk': (new['qwk'] or 0) - (old['qwk'] or 0),
            'perClassRecall': [
                {
                    'grade': grade,
                    'old': old['perClass'][grade]['recall'],
                    'new': new['perClass'][grade]['recall'],
                    'delta': (new['perClass'][grade]['recall'] or 0) - (old['perClass'][grade]['recall'] or 0),
                    'support': new['perClass'][grade]['support'],
                }
                for grade in range(5)
            ],
            'referableAtThreshold': {
                key: (new['referableAtThreshold'][key] - old['referableAtThreshold'][key])
                if isinstance(new['referableAtThreshold'][key], (int, float))
                and isinstance(old['referableAtThreshold'].get(key), (int, float))
                else None
                for key in ('sensitivity', 'specificity', 'precision', 'f1', 'tp', 'tn', 'fp', 'fn')
            },
        },
        'note': 'The older checkpoint was trained on a different split. Scores here are both measured on the robust-run test partition, not on that older holdout.',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    summary = {
        'old': {'accuracy': old['accuracy'], 'macroF1': old['macroF1'], 'qwk': old['qwk'],
                'perClassRecall': [c['recall'] for c in old['perClass']],
                'referableAtThreshold': old['referableAtThreshold']},
        'new': {'accuracy': new['accuracy'], 'macroF1': new['macroF1'], 'qwk': new['qwk'],
                'perClassRecall': [c['recall'] for c in new['perClass']],
                'referableAtThreshold': new['referableAtThreshold']},
        'output': str(args.output),
    }
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
