"""Fit rank-preserving temperature scaling, with fixed train-only model selection."""
from collections import Counter
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

METHOD = 'temperature-v1'


def softmax(logits):
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def fit_temperature(x, y, prior=1., weight=0.):
    # Cross entropy is convex in inverse temperature. Shrink sparse groups to
    # the pooled estimate using a fixed quadratic penalty on inverse temperature.
    lo, hi = .1, 4.
    for _ in range(50):
        beta = (lo + hi) / 2
        gradient = ((softmax(x * beta) * x).sum(axis=1) - x[np.arange(len(y)), y]).sum()
        if gradient + weight * (beta - 1. / prior) > 0:
            hi = beta
        else:
            lo = beta
    return 1. / beta


def fit(x, y, weight):
    pooled = fit_temperature(x, y)
    if weight is None:
        return [pooled] * 5
    temps = []
    for g in range(5):
        mask = x.argmax(axis=1) == g
        temps.append(fit_temperature(x[mask], y[mask], pooled, weight) if mask.sum() >= 20 else pooled)
    return temps


def scale(x, temps):
    return x / np.asarray(temps)[x.argmax(axis=1), None]


def metrics(x, y):
    p = softmax(x)
    confidence = p.max(axis=1)
    correct = p.argmax(axis=1) == y
    bins = np.minimum((confidence * 10).astype(int), 9)
    gaps = np.bincount(bins, weights=confidence - correct, minlength=10)
    return dict(n=len(y), accuracy=float(correct.mean()), meanConfidence=float(confidence.mean()),
                ece=float(np.abs(gaps).sum() / len(y)),
                nll=float(-np.log(p[np.arange(len(y)), y].clip(1e-300)).mean()),
                brier=float(((p - np.eye(5)[y]) ** 2).sum(axis=1).mean()))


def select(x, y):
    # Select using out-of-fold NLL, never the official test split.
    folds = np.random.default_rng(42).permutation(len(y)) % 5
    candidates = {}
    for w in [None, 100., 20., 5.]:
        out = np.empty_like(x)
        for k in range(5):
            train = folds != k
            out[~train] = scale(x[~train], fit(x[train], y[train], w))
        candidates[w] = metrics(out, y)
    best = min(candidates, key=lambda w: candidates[w]['nll'])
    return fit(x, y, best), str(best), {str(k): v for k, v in candidates.items()}


def build(rows, metadata):
    seen = {r['sha256'] for split in metadata['contract']['splits'].values() for r in split}
    counts = Counter(row['sha256'] for row in rows)
    parts = {'train': [], 'test': []}
    for row in rows:
        if row['checkpoint'] != metadata['checkpointSha256'] or row['sha256'] in seen:
            raise ValueError('Checkpoint mismatch or duplicate image')

        if (row['quality'] not in ('GOOD', 'BORDERLINE', 'UNGRADABLE')
                or type(row['grade']) is not int or row['grade'] not in range(5)
                or len(row['logits']) != 5 or not np.isfinite(row['logits']).all()):
            raise ValueError('Invalid record')
        parts[row['split']].append(row)

    def arrays(split, expected):
        if len(parts[split]) != expected:
            raise ValueError('Expected all official IDRiD records')
        usable = [r for r in parts[split] if r['quality'] != 'UNGRADABLE' and counts[r['sha256']] == 1]
        if len(usable) < expected // 2 or len({r['grade'] for r in usable}) != 5:
            raise ValueError('Insufficient coverage')
        return np.array([r['logits'] for r in usable], float), np.array([r['grade'] for r in usable])

    x, y = arrays('train', 413)
    temps, selected, scores = select(x, y)
    xt, yt = arrays('test', 103)
    raw, adjusted = metrics(xt, yt), metrics(scale(xt, temps), yt)
    approved = all(adjusted[k] < raw[k] for k in ('ece', 'nll', 'brier'))
    return dict(excludedDuplicates={k: sum(counts[r['sha256']] > 1 for r in v) for k, v in parts.items()},
                method=METHOD, checkpointSha256=metadata['checkpointSha256'],
                dataset='IDRiD', temperatures=temps, train=metrics(x, y),
                cvNllSelection=selected, cv=scores, testBefore=raw, testAfter=adjusted,
                approved=approved, clinicallyValidated=False, patientSeparationVerified=False,
                scope='Official image splits after ML quality gate. Ten equal-width top-label bins.',
                inputFingerprint=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest())


def load_profile(model_path, checkpoint):
    path = Path(model_path).with_suffix('.calibration.json')
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding='utf8'))
    temps = data['temperatures']
    if (data['method'] != METHOD or data['checkpointSha256'] != checkpoint
            or data['dataset'] != 'IDRiD' or len(temps) != 5
            or not all(type(t) in (int, float) and math.isfinite(t) and .25 <= t <= 10 for t in temps)):
        raise ValueError('Incompatible calibration profile')
    if data['approved'] is not True:
        return None
    fingerprint = data.get('inputFingerprint')
    if not isinstance(fingerprint, str) or len(fingerprint) != 64 or not all(c in '0123456789abcdef' for c in fingerprint):
        raise ValueError('Missing calibration dataset fingerprint')
    if not all(0 <= data['testAfter'][k] < data['testBefore'][k] for k in ('ece', 'brier', 'nll')):
        raise ValueError('Calibration evaluation gate failed')
    return data


if __name__ == '__main__':
    from ml_config import MODEL_PATH
    from safety import sha256_file
    parser = argparse.ArgumentParser()
    parser.add_argument('logits', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    metadata = json.loads(Path(MODEL_PATH).with_suffix('.meta.json').read_text())
    if sha256_file(MODEL_PATH) != metadata['checkpointSha256']:
        raise ValueError('Model mismatch')
    profile = build([json.loads(line) for line in args.logits.read_text().splitlines()], metadata)
    with args.output.open('x') as out:
        json.dump(profile, out, allow_nan=False, indent=2)
    print(profile['testBefore'], profile['testAfter'], 'approved:', profile['approved'])
