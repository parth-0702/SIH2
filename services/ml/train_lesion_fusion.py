"""Train and evaluate a research-only lesion-aware DR fusion head.

The raw EfficientNet logits remain one branch. A separately trained, verified
four-channel IDRiD lesion segmenter supplies mean and peak burden features for
microaneurysms, haemorrhages, hard exudates and soft exudates. This script does
not install or activate its output in the web service.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from datasets import discover, validate
from evaluate import classification
from safety import finite, new_run, save_checkpoint, sha256_file, write_json

ROOT = Path(__file__).resolve().parents[2]


def fusion_head():
    import torch
    from torch import nn

    class LesionFusion(nn.Module):
        def __init__(self):
            super().__init__()
            self.linear = nn.Linear(13, 5)
            with torch.no_grad():
                self.linear.weight.zero_()
                self.linear.bias.zero_()
                self.linear.weight[:, :5] = torch.eye(5)

        def forward(self, raw_logits, lesion_probabilities):
            if raw_logits.ndim != 2 or raw_logits.shape[1] != 5:
                raise ValueError('Raw branch must return [batch,5] logits')
            if lesion_probabilities.ndim != 4 or lesion_probabilities.shape[1] != 4:
                raise ValueError('Lesion branch must return [batch,4,height,width] probabilities')
            mean_burden = lesion_probabilities.mean(dim=(2, 3))
            peak_burden = lesion_probabilities.amax(dim=(2, 3))
            return self.linear(torch.cat((raw_logits, mean_burden, peak_burden), dim=1))

    return LesionFusion()


def _verify_lesion_provenance(model_path, report_path):
    report = json.loads(report_path.read_text(encoding='utf-8'))
    relative = next((key for key in report.get('checkpoints', {}) if key.replace('\\', '/').endswith('lesion_detection/idrid.ts')), None)
    if not relative:
        raise ValueError('Structure report does not identify the IDRiD lesion checkpoint')
    expected = report['checkpoints'][relative]
    actual = sha256_file(model_path)
    if expected != actual:
        raise ValueError('Lesion checkpoint hash does not match its structure-training report')
    return actual, report


def _quadratic_kappa(matrix):
    matrix = np.asarray(matrix, dtype=np.float64)
    total = matrix.sum()
    if total == 0:
        return None
    weights = np.fromfunction(lambda i, j: ((i - j) / 4) ** 2, (5, 5))
    expected = np.outer(matrix.sum(axis=1), matrix.sum(axis=0)) / total
    denominator = float((weights * expected).sum())
    return None if denominator == 0 else float(1 - (weights * matrix).sum() / denominator)


def main():
    parser = argparse.ArgumentParser(description='Train a research lesion-aware fusion head; never activates production.')
    parser.add_argument('--root', required=True, type=Path, help='Validated IDRiD dataset root')
    parser.add_argument('--lesion-model', required=True, type=Path)
    parser.add_argument('--lesion-report', required=True, type=Path)
    parser.add_argument('--runs-dir', type=Path, default=ROOT / 'services/ml/runs')
    parser.add_argument('--epochs', type=int, default=8)
    parser.add_argument('--confirm', action='store_true')
    args = parser.parse_args()
    if not args.confirm:
        print('Training not started; pass --confirm with verified local artifacts.', file=sys.stderr)
        return 2
    if args.epochs < 1:
        parser.error('--epochs must be positive')

    validation = validate('idrid', args.root)
    records = [record for record in discover('idrid', args.root) if 'grade' in record]
    train_records = [record for record in records if record['split'] in ('train', 'training')]
    test_records = [record for record in records if record['split'] == 'test']
    if not train_records or not test_records:
        raise ValueError('IDRiD fusion requires labelled train and official test records')

    import torch
    from inference import get_inference_engine

    lesion_hash, lesion_report = _verify_lesion_provenance(args.lesion_model, args.lesion_report)
    engine = get_inference_engine()
    raw_model = engine.model.eval()
    lesion_model = torch.jit.load(str(args.lesion_model), map_location='cpu').eval()
    for model in (raw_model, lesion_model):
        for parameter in model.parameters():
            parameter.requires_grad_(False)

    head = fusion_head()
    optimizer = torch.optim.Adam(head.parameters(), lr=1e-3)
    loss_fn = torch.nn.CrossEntropyLoss()

    def branches(record):
        with Image.open(record['image']) as source:
            rgb = source.convert('RGB')
            raw = engine.transform(rgb).unsqueeze(0)
            lesion_array = np.asarray(rgb.resize((512, 512), Image.Resampling.BILINEAR), dtype=np.float32).copy() / 255
        lesion_input = torch.from_numpy(lesion_array).permute(2, 0, 1).unsqueeze(0)
        with torch.no_grad():
            raw_logits = raw_model(raw.to(engine.device)).cpu()
            lesion_probabilities = lesion_model(lesion_input)
        finite(raw_logits, 'raw logits', shape=(1, 5))
        finite(lesion_probabilities, 'lesion probabilities', shape=(1, 4, 512, 512), probability=True)
        return raw_logits, lesion_probabilities

    torch.manual_seed(42)
    head.train()
    for epoch in range(args.epochs):
        total = 0.0
        for record in train_records:
            raw_logits, lesions = branches(record)
            optimizer.zero_grad(set_to_none=True)
            logits = head(raw_logits, lesions)
            loss = loss_fn(logits, torch.tensor([record['grade']], dtype=torch.long))
            finite(loss, 'fusion loss')
            loss.backward()
            optimizer.step()
            total += float(loss.detach())
        print(f'epoch {epoch + 1}/{args.epochs} meanLoss {total / len(train_records):.4f}', flush=True)

    head.eval()
    rows = []
    with torch.no_grad():
        for record in test_records:
            raw_logits, lesions = branches(record)
            probabilities = torch.softmax(head(raw_logits, lesions), dim=1)[0]
            finite(probabilities, 'fusion probabilities', shape=(5,), probability=True, normalized=True)
            values = probabilities.tolist()
            rows.append({
                'image': str(record['image']), 'truth': record['grade'], 'predicted': int(probabilities.argmax()),
                'confidence': float(probabilities.max()), 'referableProbability': float(sum(values[2:])),
                'probabilities': {str(index): value for index, value in enumerate(values)},
            })
    metrics = classification(rows)
    metrics['macroF1'] = float(np.mean([item['f1'] or 0 for item in metrics['perClass']]))
    metrics['quadraticWeightedKappa'] = _quadratic_kappa(metrics['confusionMatrix'])

    run = new_run(args.runs_dir, 'lesion-fusion')
    checkpoint = run / 'fusion_head.pth'
    save_checkpoint({'state_dict': head.state_dict(), 'inputContract': {'rawLogits': 5, 'lesionChannels': 4, 'features': 'mean+max'}, 'classes': 5}, checkpoint)
    report = {
        'status': 'RESEARCH_ONLY_NOT_ACTIVATED', 'clinicallyValidated': False,
        'datasetValidation': validation, 'trainImages': len(train_records), 'testImages': len(test_records),
        'rawClassifierSha256': engine.checkpoint_hash, 'lesionCheckpointSha256': lesion_hash,
        'lesionTrainingReportSha256': sha256_file(args.lesion_report), 'fusionCheckpointSha256': sha256_file(checkpoint),
        'metrics': metrics, 'lesionChannels': ['microaneurysms', 'hemorrhages', 'hardExudates', 'softExudates'],
        'activationRequirement': 'Independent review and explicit deployment integration are required.',
    }
    write_json(run / 'evaluation.json', report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
