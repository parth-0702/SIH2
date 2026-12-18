"""Evaluate actual checkpoint outputs on a labelled split. No training or fallback."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from datasets import discover, validate
from safety import finite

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
        if type(truth) is not int or type(pred) is not int:
            raise ValueError('Grades must be integers')
        finite(row['referableProbability'], 'referable probability', probability=True)
        if 'probabilities' in row:
            values = row['probabilities']
            finite([values[str(i)] for i in range(5)] if isinstance(values, dict) else values, 'class probabilities', shape=(5,), probability=True, normalized=True)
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
    result = dict(n=len(rows), accuracy=ratio(int(matrix.trace()), len(rows)), confusionMatrix=matrix.tolist(),
                referable={**binary(tp, tn, fp, fn), 'rocAuc': ratio(ranks - positive * (positive + 1) / 2, positive * negative),
                           'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn})
    result['perClass'] = []
    for grade in range(5):
        correct = int(matrix[grade, grade]); support = int(matrix[grade].sum())
        false_positive = int(matrix[:, grade].sum()) - correct
        false_negative = support - correct
        result['perClass'].append({'grade': grade, 'support': support, **binary(correct, len(rows)-correct-false_positive-false_negative, false_positive, false_negative)})
    # Non-interpolated average precision, grouping tied scores.
    found = seen = 0; average_precision = 0.; index = len(scored)
    while index:
        start = index - 1
        while start and scored[start-1][0] == scored[index-1][0]: start -= 1
        new_positive = sum(y for _, y in scored[start:index]); found += new_positive; seen += index-start
        average_precision += new_positive * found / seen
        index = start
    result['referable']['averagePrecision'] = ratio(average_precision, positive)
    bins = [{'count':0, 'scoreSum':0., 'correct':0} for _ in range(10)]
    for row in rows:
        if 'confidence' not in row: continue
        score = row['confidence']
        finite(score, 'class score', probability=True)
        bucket = bins[min(9, int(score*10))]
        bucket['count'] += 1; bucket['scoreSum'] += score; bucket['correct'] += int(row['truth'] == row['predicted'])
    n = sum(b['count'] for b in bins)
    result['calibration'] = {'n':n, 'ece':sum(abs(b['correct']-b['scoreSum']) for b in bins)/n if n else None, 'bins':bins, 'calibrated':False}
    result['errors'] = {'falseNegatives':[r for r in rows if r['truth'] >= 2 and r['predicted'] < 2],
                        'falsePositives':[r for r in rows if r['truth'] < 2 and r['predicted'] >= 2],
                        'severeUndergraded':[r for r in rows if r['truth'] >= 3 and r['predicted'] < r['truth']]}
    return result

def segmentation(truth, prediction):
    finite(truth, 'reference mask', probability=True)
    finite(prediction, 'predicted mask', probability=True)
    if not np.isin(truth, [0, 1]).all() or not np.isin(prediction, [0, 1]).all():
        raise ValueError('Segmentation metrics require binary masks')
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
        validation = validate(args.dataset, args.root)  # Checks patient leakage across ALL splits.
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
                results.append({'image': str(record['image']), 'truth': record['grade'], 'predicted': p['predictedClass'], 'referableProbability': p['referableProbability'], 'confidence':p['confidence'], 'probabilities':p['classProbabilities']})
            report = {'metrics': classification(results), 'modelVersion': engine.model_version, 'checkpointSha256': engine.checkpoint_hash, 'rejected': rejected,
                      'coverage': ratio(len(results), len(records)), 'metricScope': 'Gradeable images only; all quality exclusions listed'}
            report['metrics']['calibration']['calibrated'] = engine.calibration is not None
            report['calibrationProfile'] = engine.calibration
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
        report.update(dataset=args.dataset, split=args.split, task=args.task, results=results, datasetIdentity=validation['identity'], clinicallyValidated=False)
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(report, output, indent=2, allow_nan=False)
        print(f'Evaluation written: {args.output}')
        return 0
    except Exception as exc:
        print(f'NOT EVALUATED: {exc}', file=sys.stderr); return 1

if __name__ == '__main__': sys.exit(main())
