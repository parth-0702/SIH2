"""Collect unscaled logits on official IDRiD splits without training the classifier."""
import argparse
import hashlib
import json
from pathlib import Path

import torch
from PIL import Image
from datasets import collect
from inference import DRInferenceEngine
from quality import assess


def collect_logits(root, output, resume):
    torch.set_num_threads(4)
    model = DRInferenceEngine()
    contract = model.model_metadata['contract']
    if contract['training']['dataset'] != 'aptos2019':
        raise ValueError("This evaluation expects the APTOS checkpoint")
    seen = {r['sha256'] for split in contract['splits'].values() for r in split}
    records, info = collect("idrid", root)
    groups = {}
    cached = [json.loads(line) for line in output.read_text().splitlines()] if resume else []
    if len(cached) > len(records):
        raise ValueError('Cache is larger than dataset')
    with output.open('a' if resume else 'x', encoding='utf8') as out, torch.inference_mode():
        for i, row in enumerate(records):
            split = row['split']
            if split not in ('train', 'test') or row['grade'] not in range(5):
                raise ValueError('Expected official labelled IDRiD splits')
            digest = hashlib.sha256(row['image'].read_bytes()).hexdigest()
            if digest in seen:
                raise ValueError('Duplicate or checkpoint overlap: ' + row['id'])
            # Within-IDRiD repeated hashes are excluded as entire groups before fitting.
            patient = row.get('patient_id')
            if patient and groups.setdefault(patient, split) != split:
                raise ValueError('Patient overlap')
            if i < len(cached):
                prev = cached[i]
                if (prev['checkpoint'], prev['split'], prev['sha256'], prev['grade']) != (
                        model.checkpoint_hash, split, digest, row['grade']):
                    raise ValueError('Stale cache')
                continue
            with Image.open(row['image']) as im:
                rgb = im.convert('RGB')
                quality = assess(rgb)['status']
                x = model.transform(rgb).unsqueeze(0).to(model.device)
                logits = model.model(x)[0].cpu().tolist()
            out.write(json.dumps(dict(checkpoint=model.checkpoint_hash, split=split, sha256=digest,
                                      grade=row['grade'], quality=quality, logits=logits),
                                 allow_nan=False) + '\n')
            if i % 25 == 0:
                out.flush()
                print(i + 1, '/', len(records), flush=True)
    print('Done.', info['patientIdentifier'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    collect_logits(args.root, args.output, args.resume)
