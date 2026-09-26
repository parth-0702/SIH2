"""Evaluate actual checkpoint outputs on a labelled split. No training or fallback."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from datasets import discover, validate

def ratio(a, b):
    return float(a / b) if b else None

def binary(tp, tn, fp, fn):
    return dict(sensitivity=ratio(tp, tp + fn), specificity=ratio(tn, tn + fp),
                precision=ratio(tp, tp + fp), recall=ratio(tp, tp + fn),
                f1=ratio(2 * tp, 2 * tp + fp + fn))

def classification(rows):
    matrix = np.zeros((5, 5), dtype=int)
    tp = tn = fp = fn = 0
    for row in rows:
        truth, pred = row['truth'], row['predicted']
        if truth not in range(5) or pred not in range(5): raise ValueError('Grades must be 0–4')
        matrix[truth, pred] += 1
        tp += int(truth >= 2 and pred >= 2); tn += int(truth < 2 and pred < 2)
        fp += int(truth < 2 and pred >= 2); fn += int(truth >= 2 and pred < 2)
    # Mann–Whitney rank AUC, with half credit for tied scores; no sklearn needed.
    scored = sorted((r['referableProbability'], r['truth'] >= 2) for r in rows)
    if any(not np.isfinite(s) or not 0 <= s <= 1 for s, _ in scored): raise ValueError('Invalid score')
    positive = sum(y for _, y in scored); negative = len(scored) - positive
    ranks = 0.; index = 0
    while index < len(scored):
        end = index + 1
        while end < len(scored) and scored[end][0] == scored[index][0]: end += 1
        ranks += sum(y for _, y in scored[index:end]) * (index + 1 + end) / 2
        index = end
    return dict(n=len(rows), accuracy=ratio(int(matrix.trace()), len(rows)), confusionMatrix=matrix.tolist(),
                referable={**binary(tp, tn, fp, fn), 'rocAuc': ratio(ranks - positive * (positive + 1) / 2, positive * negative),
                           'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn})

def segmentation(truth, prediction):
    truth, prediction = np.asarray(truth, dtype=bool), np.asarray(prediction, dtype=bool)
    if truth.shape != prediction.shape: raise ValueError('Mask dimensions differ')
    tp = int((truth & prediction).sum()); tn = int((~truth & ~prediction).sum())
    fp = int((~truth & prediction).sum()); fn = int((truth & ~prediction).sum())
    return {**binary(tp, tn, fp, fn), 'dice': ratio(2 * tp, 2 * tp + fp + fn), 'iou': ratio(tp, tp + fp + fn)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('dataset', choices=['aptos2019', 'idrid', 'drive', 'messidor2'])
    parser.add_argument('--root', type=Path)
    parser.add_argument('--split', required=True)
    parser.add_argument('--task', choices=['classification', 'vessels', 'lesions'], default='classification')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        validate(args.dataset, args.root)  # Checks patient leakage across ALL splits.
        records = [r for r in discover(args.dataset, args.root) if r['split'] == args.split]
        if not records: raise ValueError('Requested split contains no images')
        results, rejected = [], []
        if args.task == 'classification':
            from inference import get_inference_engine
            from quality import assess
            engine = get_inference_engine()
            for record in records:
                if 'grade' not in record: raise ValueError(f'No DR grade for {record["image"]}. Public APTOS test.csv has no diagnosis; use a labelled split or a manifest with grades 0–4.')
                with Image.open(record['image']) as image: quality = assess(image.convert('RGB'))
                if quality['status'] == 'UNGRADABLE':
                    rejected.append({'image': str(record['image']), 'truth': record['grade'], 'quality': quality}); continue
                p = engine.predict(record['image'].read_bytes())
                results.append({'image': str(record['image']), 'truth': record['grade'], 'predicted': p['predictedClass'], 'referableProbability': p['referableProbability']})
            report = {'metrics': classification(results), 'modelVersion': engine.model_version, 'rejected': rejected,
                      'coverage': ratio(len(results), len(records)), 'metricScope': 'Gradeable images only; all quality exclusions listed'}
        else:
            import base64, io
            from structures import analyze
            for record in records:
                with Image.open(record['image']) as image: output = analyze(image.convert('RGB'), args.task)
                if output['status'] != 'available': raise RuntimeError(output['message'])
                measured = {}
                for name, encoded in output['masks'].items():
                    key = 'vessel_mask' if name == 'vessels' else name + '_mask'
                    if key not in record: continue  # Unannotated categories are unavailable, not negative.
                    with Image.open(record[key]) as mask: truth = np.asarray(mask.convert('L')) > 0
                    with Image.open(io.BytesIO(base64.b64decode(encoded.split(',', 1)[1]))) as mask: pred = np.asarray(mask.convert('L')) > 0
                    measured[name] = segmentation(truth, pred)
                if not measured: raise ValueError(f'No compatible reference masks: {record["image"]}')
                results.append({'image': str(record['image']), 'metrics': measured, 'modelVersion': output['modelVersion']})
            report = {'metricScope': 'Per image and annotated category; empty denominators are null'}
        report.update(dataset=args.dataset, split=args.split, task=args.task, results=results, targets={'sensitivity': .90, 'specificity': .85}, clinicallyValidated=False)
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f'Evaluation written: {args.output}')
        return 0
    except Exception as exc:
        print(f'NOT EVALUATED: {exc}', file=sys.stderr); return 1

if __name__ == '__main__': sys.exit(main())
