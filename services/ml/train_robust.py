"""Portable, validation-selected EfficientNet-B4 training. See TRAINING.md.

Does not modify production weights. All artifacts go into a unique research run.
"""
import argparse
import copy
import json
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image

from safety import new_run, save_checkpoint, sha256_file, write_json


def split_records(records, seed=42):
    """Deduplicate bytes and preserve connected patient/duplicate groups.

    Approximate 60/20/20 stratified group split, using ONLY source train rows.
    Existing official validation/test/external rows are never recycled.
    """
    from sklearn.model_selection import StratifiedGroupKFold
    rows = sorted(records, key=lambda r: (str(r.get('id', '')), str(r['image'])))
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen, hashes = {}, []
    for i, row in enumerate(rows):
        digest = sha256_file(row['image'])
        hashes.append(digest)
        keys = [('bytes', digest)]
        if row.get('patient_id'):
            keys.append(('patient', str(row['patient_id'])))
        for key in keys:
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    unique, groups, digests, conflicts = [], [], {}, set()
    for i, row in enumerate(rows):
        digest = hashes[i]
        if digest in conflicts:
            continue
        if digest in digests:
            if digests[digest] != row['grade']:
                # APTOS has a few byte-identical train files with disagreeing labels.
                # Exclude the whole group; do not invent a grade.
                conflicts.add(digest)
            continue
        digests[digest] = row['grade']
        unique.append({**row, 'sha256': digest})
        groups.append(find(i))
    if conflicts:
        kept, kept_groups = [], []
        for row, group in zip(unique, groups):
            if row['sha256'] not in conflicts:
                kept.append(row)
                kept_groups.append(group)
        unique, groups = kept, kept_groups
    y = np.array([r['grade'] for r in unique])
    groups = np.array(groups)
    if any(len(set(groups[y == c])) < 5 for c in range(5)):
        raise ValueError('Need at least five independent groups per grade for this split')
    outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    development, test = next(outer.split(np.zeros(len(y)), y, groups))
    inner = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=seed + 1)
    train, val = next(inner.split(development, y[development], groups[development]))
    indices = [development[train], development[val], test]
    splits = {}
    for name, ids in zip(('train', 'validation', 'test'), indices):
        if set(y[ids]) != set(range(5)):
            raise ValueError(f'{name} is missing a grade; supply more independent data')
        splits[name] = [unique[int(i)] for i in ids]
    for a, b in ((0, 1), (0, 2), (1, 2)):
        if set(groups[indices[a]]) & set(groups[indices[b]]):
            raise RuntimeError('Group leakage detected')
    removed = len(rows) - len(unique)
    return splits, {'exactDuplicatesRemoved': removed, 'conflictingByteGroupsExcluded': len(conflicts)}


def metrics(truth, probabilities, referable_threshold=0.5):
    """Five-class metrics plus referable-DR scored from P(2)+P(3)+P(4).

    classification() still reports the argmax grade>=2 operating point.
    referableAtThreshold uses the probability sum against referable_threshold.
    """
    from sklearn.metrics import accuracy_score, cohen_kappa_score, precision_recall_fscore_support
    from evaluate import binary, classification
    probabilities = np.asarray(probabilities, dtype=np.float64)
    if probabilities.ndim != 2 or probabilities.shape[1] != 5:
        raise ValueError('Probabilities must have shape [N, 5]')
    if not 0 < referable_threshold < 1:
        raise ValueError('referable_threshold must be in (0, 1)')
    predicted = probabilities.argmax(1)
    referable_probability = probabilities[:, 2:].sum(1)
    result = classification([
        {'truth': int(y), 'predicted': int(p), 'referableProbability': float(score),
         'confidence': float(prob.max())}
        for y, p, prob, score in zip(truth, predicted, probabilities, referable_probability)
    ])
    macro_precision, macro_recall, macro_f1, _ = precision_recall_fscore_support(
        truth, predicted, labels=list(range(5)), average='macro', zero_division=0)
    _, _, weighted_f1, _ = precision_recall_fscore_support(
        truth, predicted, labels=list(range(5)), average='weighted', zero_division=0)
    result.update(accuracy=float(accuracy_score(truth, predicted)),
                  macroPrecision=float(macro_precision), macroRecall=float(macro_recall),
                  macroF1=float(macro_f1), weightedF1=float(weighted_f1))
    qwk = float(cohen_kappa_score(truth, predicted, labels=list(range(5)), weights='quadratic'))
    result['qwk'] = qwk if math.isfinite(qwk) else None
    truth_ref = np.asarray(truth) >= 2
    pred_ref = referable_probability >= referable_threshold
    tp = int((pred_ref & truth_ref).sum())
    tn = int((~pred_ref & ~truth_ref).sum())
    fp = int((pred_ref & ~truth_ref).sum())
    fn = int((~pred_ref & truth_ref).sum())
    result['referableThreshold'] = float(referable_threshold)
    result['referableAtThreshold'] = {**binary(tp, tn, fp, fn), 'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn,
                                      'rule': 'P(grade 2)+P(grade 3)+P(grade 4) >= threshold'}
    result.pop('errors')
    return result


def atomic_save(value, path):
    """Replace only trainer-owned rolling artifacts in the unique run directory."""
    import torch
    temporary = path.with_suffix('.tmp')
    torch.save(value, temporary)
    temporary.replace(path)


def fit(args, splits, info, dedupe):
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
    from torchvision import transforms
    from torchvision.models import efficientnet_b4, EfficientNet_B4_Weights
    from ml_config import IMAGE_SIZE, NORMALIZE_MEAN, NORMALIZE_STD, CLASS_LABELS
    from inference import build_transforms
    from train import select_device

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = select_device()
    if getattr(args, 'require_cuda', False) and device.type != 'cuda':
        raise RuntimeError('GPU required for this run')
    selection = getattr(args, 'selection', 'macroF1')
    cache = getattr(args, 'resize_cache', False)
    if device.type == 'cuda':
        torch.backends.cudnn.benchmark = False
    print(f'Device: {device}; CUDA GPU: {torch.cuda.get_device_name(0) if device.type == "cuda" else "none"}', flush=True)
    augment = transforms.Compose([
        transforms.Resize(IMAGE_SIZE), transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(), transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=.1, contrast=.1, saturation=.05),
        transforms.ToTensor(), transforms.Normalize(NORMALIZE_MEAN, NORMALIZE_STD),
    ])

    class Eyes(Dataset):
        def __init__(self, rows, transform):
            self.rows, self.transform = rows, transform
        def __len__(self):
            return len(self.rows)
        def __getitem__(self, index):
            row = self.rows[index]
            if cache:
                path = Path(getattr(args, 'cache_dir', run / 'resized')) / (row['sha256'] + '.png')
                if not path.exists():
                    with Image.open(row['image']) as image:
                        resized = transforms.Resize(IMAGE_SIZE)(image.convert('RGB'))
                        resized.save(path, compress_level=1)
                with Image.open(path) as image:
                    return self.transform(image.convert('RGB')), row['grade']
            with Image.open(row['image']) as image:
                return self.transform(image.convert('RGB')), row['grade']

    # Zero workers works on Windows and notebooks without spawn/pickling surprises.
    def loader(name, training=False):
        return DataLoader(Eyes(splits[name], augment if training else build_transforms()),
                          batch_size=args.batch_size, shuffle=training, num_workers=0,
                          pin_memory=device.type == 'cuda')

    train_loader = loader('train', True)
    eval_loaders = {name: loader(name) for name in splits}
    contract = {
        'schema': 1, 'architecture': 'efficientnet_b4 Dropout(0.4)+Linear(1792, 5)',
        'preprocessing': {'size': list(IMAGE_SIZE), 'mean': NORMALIZE_MEAN, 'std': NORMALIZE_STD},
        'training': {k: v for k, v in vars(args).items()
                     if k not in ('root', 'runs_dir', 'resume', 'fine_tune_from', 'output',
                                  'confirm', 'prepare_only', 'evaluate_test')},
        'splits': {name: [{k: str(r[k]) if isinstance(r[k], Path) else r[k]
                          for k in ('id', 'grade', 'patient_id', 'sha256') if k in r}
                         for r in rows] for name, rows in splits.items()},
    }
    saved = None
    if args.resume:
        # last.pth is a trusted local trainer artifact (optimizer, RNG, history), not a bare state dict.
        saved = torch.load(args.resume, map_location='cpu', weights_only=False)
        if saved['contract'] != contract:
            raise ValueError('Resume data/configuration mismatch; use the original settings and seed')
        if saved['stopped'] or saved['epoch'] >= args.epochs:
            raise ValueError('This run is complete or early-stopped; start a new experiment')
    fine_tune_from = getattr(args, 'fine_tune_from', None)
    weights = None if saved or fine_tune_from or args.random_init else EfficientNet_B4_Weights.IMAGENET1K_V1
    model = efficientnet_b4(weights=weights)
    model.classifier = nn.Sequential(nn.Dropout(.4, inplace=True), nn.Linear(model.classifier[1].in_features, 5))
    starting_checkpoint = None
    if fine_tune_from:
        state = torch.load(fine_tune_from, map_location='cpu', weights_only=True)
        if isinstance(state, dict) and 'state_dict' in state:
            state = state['state_dict']
        model.load_state_dict(state, strict=True)
        starting_checkpoint = {'path': str(Path(fine_tune_from).resolve()),
                               'sha256': sha256_file(fine_tune_from)}
    model.to(device)
    # Freeze BN statistics for tiny physical batches; accumulation does not fix BN.
    optimizer = torch.optim.AdamW([
        {'params': model.features.parameters(), 'lr': args.lr / 10},
        {'params': model.classifier.parameters(), 'lr': args.lr},
    ], weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='max', factor=.5, patience=2)
    scaler = torch.amp.GradScaler('cuda', enabled=device.type == 'cuda')
    counts = np.bincount([r['grade'] for r in splits['train']], minlength=5)
    class_weighting = getattr(args, 'class_weighting', 'sqrt-balanced')
    if class_weighting == 'none':
        class_weights = None
    else:
        class_weights = counts.sum() / (5 * counts)
        if class_weighting == 'sqrt-balanced':
            class_weights = np.sqrt(class_weights)
        class_weights /= class_weights.mean()
    criterion = nn.CrossEntropyLoss(weight=None if class_weights is None else
                                    torch.tensor(class_weights, dtype=torch.float32, device=device),
                                    label_smoothing=.05, reduction='none')
    run = new_run(args.runs_dir, 'robust')
    if cache:
        (run / 'resized').mkdir()
    write_json(run / 'run.json', {'contract': contract, 'source': info,
                                 'deduplication': dedupe, 'classCounts': counts.tolist(),
                                 'torchVersion': str(torch.__version__), 'device': str(device),
                                 'patientLevelIndependence': 'Patient-level independence cannot be verified for this dataset.'
                                 if not all(r.get('patient_id') for rows in splits.values() for r in rows)
                                 else 'patient_id present on every split row'})
    print(f'Run: {run.resolve()}', flush=True)
    history, best_state, best_score, best_epoch, stale, start = [], None, -math.inf, 0, 0, 0
    if saved:
        model.load_state_dict(saved['model'])
        optimizer.load_state_dict(saved['optimizer'])
        scheduler.load_state_dict(saved['scheduler'])
        scaler.load_state_dict(saved['scaler'])
        history, best_state = saved['history'], saved['bestModel']
        best_score, best_epoch, stale, start = saved['bestScore'], saved['bestEpoch'], saved['stale'], saved['epoch']
        torch.set_rng_state(saved['rng'])
        if device.type == 'cuda' and saved['cudaRng']:
            torch.cuda.set_rng_state_all(saved['cudaRng'])
        random.setstate(saved['pythonRng'])
        atomic_save(best_state, run / 'classifier.pth')
        del saved

    @torch.no_grad()
    def score(data):
        model.eval()
        truth, probabilities, total = [], [], 0.
        for x, y in data:
            if getattr(args, 'require_cuda', False) and len(truth) % 320 == 0:
                print(f'Evaluating {len(truth)}/{len(data.dataset)}', flush=True)
            x, y = x.to(device), y.to(device)
            logits = model(x)
            if not torch.isfinite(logits).all():
                raise ValueError('Non-finite evaluation logits')
            total += nn.functional.cross_entropy(logits, y, reduction='sum').item()
            truth.extend(y.cpu().tolist())
            probabilities.extend(logits.softmax(1).cpu().tolist())
        return {'loss': total / len(truth), **metrics(truth, probabilities, args.referable_threshold)}

    for epoch in range(start, args.epochs):
        model.train()
        warmup = epoch < args.warmup_epochs
        for p in model.features.parameters():
            p.requires_grad_(not warmup)
        if warmup:
            model.features.eval()
        for layer in model.modules():
            if isinstance(layer, nn.modules.batchnorm._BatchNorm):
                layer.eval()
        optimizer.zero_grad(set_to_none=True)
        total, seen = 0., 0
        for step, (x, y) in enumerate(train_loader):
            x, y = x.to(device), y.to(device)
            # Exact sample normalization includes the final partial accumulation window.
            window_start = (step // args.accumulate) * args.accumulate * args.batch_size
            window_size = min(args.accumulate * args.batch_size, len(splits['train']) - window_start)
            with torch.autocast(device_type=device.type, enabled=device.type == 'cuda'):
                logits = model(x)
                losses = criterion(logits, y)
                loss = losses.sum() / window_size
            if not torch.isfinite(loss):
                raise ValueError('Non-finite training loss; run aborted')
            scaler.scale(loss).backward()
            total += losses.detach().sum().item()
            seen += len(y)
            if (step + 1) % args.accumulate == 0 or step + 1 == len(train_loader):
                scaler.unscale_(optimizer)
                # AMP can produce rare non-finite grads; skip the step instead of aborting the run.
                grad_norm = nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=False)
                if not torch.isfinite(grad_norm):
                    print(f'WARNING: non-finite gradients at epoch {epoch+1} step {step+1}; skipping optimizer step', flush=True)
                    optimizer.zero_grad(set_to_none=True)
                    scaler.update()
                    continue
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad(set_to_none=True)
                if getattr(args, 'require_cuda', False) and (seen == window_size or seen % 160 == 0):
                    print(f'Epoch {epoch+1} | {seen}/{len(splits["train"])} | loss {total/seen:.5f} | '
                          f'{logits.device} peak {torch.cuda.max_memory_allocated()/2**20:.0f} MiB', flush=True)
        train_metrics = score(eval_loaders['train'])
        val_metrics = score(eval_loaders['validation'])
        score_value = val_metrics[selection]
        if score_value > best_score + .001:
            best_score, best_epoch, stale = score_value, epoch + 1, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            atomic_save(best_state, run / 'classifier.pth')
        elif not warmup:
            stale += 1
        if not warmup:
            scheduler.step(score_value)
        row = {'epoch': epoch + 1, 'augmentedWeightedLoss': total / seen,
               'train': train_metrics, 'validation': val_metrics,
               'learningRates': [g['lr'] for g in optimizer.param_groups]}
        history.append(row)
        write_json(run / f'epoch-{epoch+1:03d}.json', row)
        stopped = stale >= args.patience
        atomic_save({'contract': contract, 'epoch': epoch + 1, 'model': model.state_dict(),
                     'optimizer': optimizer.state_dict(), 'scheduler': scheduler.state_dict(),
                     'scaler': scaler.state_dict(), 'bestModel': best_state, 'bestScore': best_score,
                     'bestEpoch': best_epoch, 'stale': stale, 'history': history, 'stopped': stopped,
                     'rng': torch.get_rng_state(), 'pythonRng': random.getstate(),
                     'cudaRng': torch.cuda.get_rng_state_all() if device.type == 'cuda' else []}, run / 'last.pth')
        print(f'Epoch {epoch+1}: train acc={train_metrics["accuracy"]:.4f}, val acc={val_metrics["accuracy"]:.4f}, '
              f'val macro F1={val_metrics["macroF1"]:.4f}, val QWK={val_metrics["qwk"]}, stale={stale}', flush=True)
        if stopped:
            break
    model.load_state_dict(best_state)
    best = history[best_epoch - 1]
    gap = best['train']['accuracy'] - best['validation']['accuracy']
    warnings = []
    if gap > .1:
        warnings.append('Train/validation accuracy gap >10 percentage points: investigate overfitting or split shift.')
    if best['train']['macroF1'] < .6 and best['validation']['macroF1'] < .6:
        warnings.append('Both macro F1 scores <0.6: investigate underfitting, labels, class imbalance and image quality.')
    for item in best['validation']['perClass']:
        if item['recall'] is not None and item['recall'] < .5:
            warnings.append(f'Validation recall below 0.5 for grade {item["grade"]}.')
    output = getattr(args, 'output', None)
    final_checkpoint = run / 'classifier.pth'
    if output:
        save_checkpoint(best_state, output)
        final_checkpoint = Path(output)
    result = {'architecture': contract['architecture'], 'startingCheckpoint': starting_checkpoint,
              'dataset': args.dataset, 'trainingConfiguration': contract['training'],
              'learningRate': args.lr, 'batchSize': args.batch_size, 'epochs': args.epochs,
              'randomSeed': args.seed, 'classWeighting': class_weighting,
              'classWeights': None if class_weights is None else class_weights.tolist(),
              'preprocessing': contract['preprocessing'],
              'classMapping': {str(key): value for key, value in CLASS_LABELS.items()},
              'bestEpoch': best_epoch, 'bestValidationMacroF1': best['validation']['macroF1'],
              'bestValidationMetrics': best['validation'],
              'selectionMetric': 'validation QWK' if selection == 'qwk' else 'validation macro F1',
              'history': history, 'fitWarnings': warnings,
              'diagnosticLimit': 'Heuristics cannot prove the absence of overfit or underfit.',
              'patientLevelSeparation': all(r.get('patient_id') for rows in splits.values() for r in rows),
              'test': score(eval_loaders['test']) if args.evaluate_test else None,
              'testPolicy': 'Evaluate only after locking the recipe; do not tune against test results.',
              'checkpoint': str(final_checkpoint.resolve()),
              'checkpointSha256': sha256_file(final_checkpoint),
              'grades': list(CLASS_LABELS.values()), 'clinicallyValidated': False, 'contract': contract}
    write_json(run / 'classifier.meta.json', result)
    if output:
        write_json(final_checkpoint.with_suffix('.meta.json'), result)
    print(f'Best checkpoint: {final_checkpoint}', flush=True)
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', choices=['aptos2019', 'idrid'], default='aptos2019')
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--runs-dir', type=Path, default=Path(__file__).parent / 'runs')
    parser.add_argument('--epochs', type=int, default=30)
    parser.add_argument('--warmup-epochs', type=int, default=2)
    parser.add_argument('--batch-size', type=int, default=1)
    parser.add_argument('--accumulate', type=int, default=16)
    parser.add_argument('--lr', type=float, default=3e-4)
    parser.add_argument('--patience', type=int, default=6)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--referable-threshold', type=float, default=0.5,
                        help='Operating point on P(2)+P(3)+P(4). Does not change application defaults.')
    checkpoint_group = parser.add_mutually_exclusive_group()
    checkpoint_group.add_argument('--resume', type=Path,
                                  help='Resume an interrupted run from its trainer-owned last.pth snapshot.')
    checkpoint_group.add_argument('--fine-tune-from', type=Path,
                                  help='Start a new fine-tuning run from a compatible bare model state_dict.')
    parser.add_argument('--output', type=Path,
                        help='Optional separate candidate checkpoint path; existing checkpoint or metadata files are never overwritten.')
    parser.add_argument('--class-weighting', choices=['sqrt-balanced', 'balanced', 'none'],
                        default='sqrt-balanced',
                        help='Training-loss class weighting; default preserves the existing robust recipe.')
    parser.add_argument('--random-init', action='store_true', help='Controlled baseline only; default uses ImageNet weights')
    parser.add_argument('--prepare-only', action='store_true', help='Validate and save split manifest without loading a model')
    parser.add_argument('--evaluate-test', action='store_true', help='Score reserved test set once after selecting the best epoch')
    parser.add_argument('--confirm', action='store_true')
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.accumulate, args.patience) < 1:
        parser.error('epochs, batch size, accumulation and patience must be positive')
    if not 0 <= args.warmup_epochs < args.epochs or not math.isfinite(args.lr) or args.lr <= 0:
        parser.error('Require 0 <= warmup epochs < epochs and a positive finite learning rate')
    if not 0 < args.referable_threshold < 1:
        parser.error('referable-threshold must be in (0, 1)')
    if args.random_init and args.fine_tune_from:
        parser.error('--random-init and --fine-tune-from are mutually exclusive')
    if args.resume and not args.resume.is_file():
        parser.error(f'Resume checkpoint does not exist: {args.resume}')
    if args.fine_tune_from and not args.fine_tune_from.is_file():
        parser.error(f'Fine-tuning checkpoint does not exist: {args.fine_tune_from}')
    if args.output and (args.output.exists() or args.output.with_suffix('.meta.json').exists()):
        parser.error(f'Refusing to overwrite output checkpoint or metadata: {args.output}')
    if args.output and args.fine_tune_from and args.output.resolve() == args.fine_tune_from.resolve():
        parser.error('Output checkpoint must differ from the fine-tuning checkpoint')
    if not args.confirm and not args.prepare_only:
        parser.error('Pass --confirm to train, or --prepare-only to inspect data')
    from train import labelled_training_records
    records, info = labelled_training_records(args.dataset, args.root)
    splits, dedupe = split_records(records, args.seed)
    summary = {name: {'n': len(rows), 'grades': np.bincount([r['grade'] for r in rows], minlength=5).tolist()}
               for name, rows in splits.items()}
    print(json.dumps({'splits': summary, **dedupe,
                      'patientIdentity': info.get('patientIdentifier'),
                      'patientLevelIndependence': 'Patient-level independence cannot be verified for this dataset.'},
                     indent=2), flush=True)
    if args.prepare_only:
        run = new_run(args.runs_dir, 'split')
        write_json(run / 'splits.json', {'deduplication': dedupe,
                                         'splits': {name: [{k: str(v) if isinstance(v, Path) else v for k, v in row.items()}
                                                           for row in rows] for name, rows in splits.items()}})
        print(run.resolve())
    else:
        fit(args, splits, info, dedupe)


if __name__ == '__main__':
    main()
