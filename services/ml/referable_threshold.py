"""Exploratory threshold diagnostics on training images; NOT independent validation.

The validation slice is taken only from images that the training split kept
(SHA-256 digest >= 0.2). The final holdout (digest < 0.2) is not used to pick
the threshold, but the proposed tuning slice was used to fit the checkpoint.
The holdout was inspected across epochs. APTOS has no verified patient IDs.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluate import binary, classification
from inference import build_classifier, build_transforms
from train import assign_holdout, labelled_training_records, select_device

GRID = [i / 20 for i in range(1, 20)]
CHECKPOINT = ROOT / 'services' / 'ml' / 'models' / 'balanced_efficientnet_b4_dr.pth'
EPOCH5 = ROOT / 'services' / 'ml' / 'models' / 'balanced_efficientnet_b4_dr_epoch5.meta.json'


def digest(key):
    import hashlib
    return int(hashlib.sha256(str(key).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def scores(model, rows, transform, device):
    import torch
    packed = []
    model.eval()
    with torch.no_grad():
        for record in rows:
            with Image.open(record['image']) as image:
                logits = model(transform(image.convert('RGB')).unsqueeze(0).to(device))
            probabilities = torch.softmax(logits, dim=1)[0].detach().cpu().numpy()
            packed.append({
                'truth': int(record['grade']),
                'predicted': int(probabilities.argmax()),
                'referableProbability': float(probabilities[2:].sum()),
            })
    return packed


def operating_point(rows, threshold):
    tp = tn = fp = fn = 0
    for row in rows:
        referable = row['referableProbability'] >= threshold
        truth = row['truth'] >= 2
        tp += int(referable and truth)
        tn += int((not referable) and (not truth))
        fp += int(referable and (not truth))
        fn += int((not referable) and truth)
    return {'threshold': threshold, **binary(tp, tn, fp, fn), 'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn}


def youden(row):
    sensitivity = row['sensitivity'] if row['sensitivity'] is not None else -1
    specificity = row['specificity'] if row['specificity'] is not None else -1
    return sensitivity + specificity - 1


def per_class(matrix):
    total = sum(sum(row) for row in matrix)
    rows = []
    for grade in range(5):
        tp = matrix[grade][grade]
        fp = sum(matrix[i][grade] for i in range(5) if i != grade)
        fn = sum(matrix[grade][j] for j in range(5) if j != grade)
        tn = total - tp - fp - fn
        rows.append({'grade': grade, **binary(tp, tn, fp, fn), 'support': sum(matrix[grade])})
    return rows


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Exploratory in-sample threshold analysis; NOT validation.')
    parser.add_argument('--exploratory', action='store_true')
    args = parser.parse_args()
    if not args.exploratory:
        print('REFUSED: the proposed validation slice was used to fit this checkpoint. '
              'Reserve a separate validation cohort before fitting. '
              '--exploratory permits only explicitly labelled in-sample diagnostics.', file=sys.stderr)
        return 2
    if not CHECKPOINT.is_file():
        print('NOT EVALUATED: checkpoint missing', file=sys.stderr)
        return 1
    records, info = labelled_training_records('aptos2019', ROOT / 'data' / 'aptos2019-blindness-detection')
    train, holdout = assign_holdout(records, 0.2)
    validation, fit = [], []
    for record in train:
        key = record.get('patient_id') or record.get('id') or record['image'].name
        (validation if digest(key) < 0.4 else fit).append(record)
    if not validation or not holdout:
        raise RuntimeError('Validation or holdout slice is empty.')
    import torch
    device = select_device()
    model = build_classifier()
    model.load_state_dict(torch.load(CHECKPOINT, map_location=device))
    model.to(device).eval()
    transform = build_transforms()
    print(f'device: {device}', flush=True)
    print(f'validation {len(validation)} holdout {len(holdout)} fit-only {len(fit)}', flush=True)
    validation_scores = scores(model, validation, transform, device)
    candidates = [operating_point(validation_scores, threshold) for threshold in GRID]
    chosen = max(candidates, key=lambda row: (youden(row), row['threshold']))
    holdout_scores = scores(model, holdout, transform, device)
    holdout_point = operating_point(holdout_scores, chosen['threshold'])
    argmax = classification(holdout_scores)
    report = {
        'checkpoint': str(CHECKPOINT),
        'patientLevelSeparation': False,
        'imageLevelHoldout': True,
        'status': 'EXPLORATORY_IN_SAMPLE_NOT_VALIDATION',
        'limitation': 'Threshold tuning images were used to FIT this checkpoint. This is in-sample tuning, not independent validation. The holdout has also been inspected across epochs. APTOS public files do not establish patient separation. Do not deploy this threshold or report unbiased final-test performance.',
        'validationImages': len(validation),
        'holdoutImages': len(holdout),
        'rule': 'Maximum Youden J on thresholds 0.05, 0.10, ..., 0.95. Ties take the higher threshold. The holdout was not used to choose it.',
        'validationCandidates': candidates,
        'chosenThreshold': chosen,
        'holdoutAtChosenThreshold': holdout_point,
        'holdoutArgmaxGradeAtLeast2': argmax,
        'perClassFromArgmax': per_class(argmax['confusionMatrix']),
        'predictionDistribution': [sum(row[grade] for row in argmax['confusionMatrix']) for grade in range(5)],
        'target': {'sensitivity': 0.9, 'specificity': 0.85},
        'exploratoryTargetComparison': bool(
            holdout_point['sensitivity'] is not None
            and holdout_point['specificity'] is not None
            and holdout_point['sensitivity'] > 0.9
            and holdout_point['specificity'] > 0.85
        ),
        'datasetInfo': {key: info.get(key) for key in ('patientIdentifier', 'labelled') if key in info},
        'clinicallyValidated': False,
    }
    if EPOCH5.is_file():
        previous = json.loads(EPOCH5.read_text(encoding='utf-8'))
        report['epoch5Holdout'] = previous.get('holdout')
    from datetime import datetime, timezone
    destination = CHECKPOINT.with_name('referable_threshold_exploratory_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f') + '.json')
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'chosen': chosen, 'holdout': holdout_point, 'argmaxReferable': argmax['referable']}, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
