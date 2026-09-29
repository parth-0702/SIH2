"""Train vessel, lesion, optic-disc, and landmark models on CPU.

Does not start on import. Does not use CUDA, so it can run beside the DR
classifier. Official DRIVE test vessel masks are not in this download; vessel
scores use a deterministic image holdout of the training set. IDRiD segmentation
and localization use the official test folders. Missing soft-exudate files are
ignored, not treated as empty lesions. Neovascularization is not trained.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from safety import finite, new_run, sha256_file, write_json

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data'
MODELS = Path(__file__).resolve().parent / 'models'
SIZE = 512


def device():
    import torch
    torch.set_num_threads(2)
    return torch.device('cpu')


def unet(out_channels):
    import torch
    from torch import nn

    class Block(nn.Module):
        def __init__(self, incoming, outgoing):
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(incoming, outgoing, 3, padding=1), nn.ReLU(inplace=True),
                nn.Conv2d(outgoing, outgoing, 3, padding=1), nn.ReLU(inplace=True),
            )
        def forward(self, x):
            return self.net(x)

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.e1, self.e2, self.e3 = Block(3, 16), Block(16, 32), Block(32, 64)
            self.pool = nn.MaxPool2d(2)
            self.u2, self.d2 = nn.ConvTranspose2d(64, 32, 2, stride=2), Block(64, 32)
            self.u1, self.d1 = nn.ConvTranspose2d(32, 16, 2, stride=2), Block(32, 16)
            self.out = nn.Conv2d(16, out_channels, 1)
        def forward(self, x):
            a = self.e1(x)
            b = self.e2(self.pool(a))
            c = self.e3(self.pool(b))
            y = self.d2(torch.cat([self.u2(c), b], 1))
            return self.out(self.d1(torch.cat([self.u1(y), a], 1)))
    return Model()


def localizer():
    import torch
    from torch import nn

    class Locator(nn.Module):
        def __init__(self):
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(3, 16, 5, stride=2, padding=2), nn.ReLU(inplace=True),
                nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.ReLU(inplace=True),
                nn.Conv2d(32, 64, 3, stride=2, padding=1), nn.ReLU(inplace=True),
                nn.AdaptiveAvgPool2d(1),
            )
            self.fc = nn.Linear(64, 4)
        def forward(self, x):
            return torch.sigmoid(self.fc(self.net(x).flatten(1)))
    return Locator()


def tensor_image(path, size):
    import torch
    with Image.open(path) as image:
        image = image.convert('RGB').resize((size, size), Image.Resampling.BILINEAR)
        array = np.asarray(image, dtype=np.float32) / 255
    return torch.from_numpy(array).permute(2, 0, 1)


def tensor_mask(path, size):
    import torch
    with Image.open(path) as image:
        image = image.convert('L').resize((size, size), Image.Resampling.NEAREST)
        array = np.asarray(image, dtype=np.float32) > 0
    return torch.from_numpy(array.astype(np.float32))


def holdout(paths, fraction=0.2):
    if len(paths) < 2:
        raise ValueError("At least two images are required for a training holdout")
    chosen = []
    for path in sorted(paths, key=lambda item: item.name):
        digest = int(hashlib.sha256(path.name.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        if digest < fraction:
            chosen.append(path)
    if not chosen or len(chosen) == len(paths):
        ordered = sorted(paths, key=lambda item: item.name)
        cut = max(1, len(ordered) // 5)
        return ordered[cut:], ordered[:cut]
    train = [path for path in paths if path not in chosen]
    return train, chosen


def export_script(model, channels, path):
    import torch
    from torch import nn

    class Probabilities(nn.Module):
        def __init__(self, network):
            super().__init__()
            self.network = network
        def forward(self, x):
            return torch.sigmoid(self.network(x))

    path.parent.mkdir(parents=True, exist_ok=True)
    wrapper = Probabilities(model.cpu().eval())
    traced = torch.jit.trace(wrapper, torch.zeros(1, 3, SIZE, SIZE))
    with path.open('xb') as stream:
        stream.write(traced.save_to_buffer())
    with torch.no_grad():
        sample = traced(torch.zeros(1, 3, SIZE, SIZE))
    if tuple(sample.shape) != (1, channels, SIZE, SIZE):
        raise RuntimeError(f'Exported {path.name} shape {tuple(sample.shape)}')


def fit_segmentation(samples, channels, epochs, path):
    import torch
    from torch import nn
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    model = unet(channels).to(device())
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    if not samples:
        raise RuntimeError(f'No training samples for {path}. Data root is {DATA}.')
    positives = torch.zeros(channels)
    counted = torch.zeros(channels)
    for _image, target, valid in samples:
        finite(_image, 'training image', shape=(3, SIZE, SIZE), probability=True)
        finite(target, 'training mask', shape=(channels, SIZE, SIZE), probability=True)
        finite(valid, 'annotation availability', shape=(channels, SIZE, SIZE), probability=True)
        if not bool(valid.any()):
            raise ValueError('Training image has no available reference annotations')
        for channel in range(channels):
            usable = valid[channel] > 0
            positives[channel] += (target[channel] * usable).sum()
            counted[channel] += usable.sum()
    weights = []
    for channel in range(channels):
        positive = float(positives[channel])
        negative = float(counted[channel] - positives[channel])
        weights.append(1.0 if positive < 1 else max(1.0, min(50.0, negative / positive)))
    print(f'{path.name} training images {len(samples)} positive weights {weights}', flush=True)
    loss_fn = nn.BCEWithLogitsLoss(reduction='none', pos_weight=torch.tensor(weights).view(1, channels, 1, 1))
    model.train()
    for epoch in range(epochs):
        total = 0.0
        for image, target, valid in samples:
            image = image.unsqueeze(0)
            target = target.unsqueeze(0)
            valid = valid.unsqueeze(0)
            optimizer.zero_grad(set_to_none=True)
            logits = model(image)
            finite(logits, "segmentation logits", shape=tuple(target.shape))
            loss = loss_fn(logits, target)
            loss = (loss * valid).sum() / valid.sum().clamp_min(1)
            finite(loss, "training loss")
            loss.backward()
            optimizer.step()
            total += float(loss.detach())
        print(f'{path.name} epoch {epoch + 1}/{epochs} meanLoss {total / max(len(samples), 1):.4f}', flush=True)
    export_script(model, channels, path)
    return model.eval()


def score_masks(model, rows):
    import torch
    from evaluate import segmentation
    model.eval()
    measured = []
    with torch.no_grad():
        for image, target, valid in rows:
            probabilities = torch.sigmoid(model(image.unsqueeze(0)))[0]
            finite(probabilities, "mask probabilities", shape=tuple(target.shape), probability=True)
            for channel in range(target.shape[0]):
                if float(valid[channel].mean()) == 0:
                    continue
                truth = target[channel].numpy() > 0.5
                prediction = probabilities[channel].numpy() >= 0.5
                measured.append(segmentation(truth, prediction))
    if not measured:
        return None
    keys = ('dice', 'iou', 'sensitivity', 'specificity')
    return {key: float(np.mean([row[key] for row in measured if row[key] is not None])) if any(row[key] is not None for row in measured) else None for key in keys} | {'n': len(measured)}


def train_vessels():
    images = sorted((DATA / 'drive' / 'training' / 'images').glob('*.tif'))
    manuals = DATA / 'drive' / 'training' / '1st_manual'
    pairs = []
    for image in images:
        mask = manuals / f"{image.name.split('_')[0]}_manual1.gif"
        if not mask.is_file():
            raise FileNotFoundError(mask)
        pairs.append((image, mask))
    train_pairs, eval_pairs = holdout([image for image, _mask in pairs])
    eval_names = {path.name for path in eval_pairs}
    import torch
    def rows_for(names):
        packed = []
        for image, mask in pairs:
            if image.name not in names:
                continue
            packed.append((tensor_image(image, SIZE), tensor_mask(mask, SIZE).unsqueeze(0), torch.ones(1, SIZE, SIZE)))
        return packed
    train_names = {path.name for path in train_pairs}
    model = fit_segmentation(rows_for(train_names), 1, 20, MODELS / 'vessel_segmentation' / 'model.ts')
    metrics = score_masks(model, rows_for(eval_names))
    return {'task': 'vessels', 'train': sorted(train_names), 'evaluationImages': sorted(eval_names), 'metrics': metrics, 'note': 'Official DRIVE test vessel masks are absent (FOV masks only). These scores are an image holdout of the 20 training images, not the official test set.'}


def lesion_rows(split):
    import torch
    base = DATA / 'idrid' / 'A. Segmentation'
    images = sorted((base / '1. Original Images' / split).glob('*.jpg'))
    folders = {
        'microaneurysms': base / '2. All Segmentation Groundtruths' / split / '1. Microaneurysms',
        'hemorrhages': base / '2. All Segmentation Groundtruths' / split / '2. Haemorrhages',
        'hard': base / '2. All Segmentation Groundtruths' / split / '3. Hard Exudates',
        'soft': base / '2. All Segmentation Groundtruths' / split / '4. Soft Exudates',
    }
    rows = []
    for image in images:
        planes, valid = [], []
        for folder in folders.values():
            matches = [path for path in folder.glob('*') if path.stem == image.stem or path.stem.startswith(image.stem + '_')]
            if len(matches) == 1:
                planes.append(tensor_mask(matches[0], SIZE))
                valid.append(torch.ones(SIZE, SIZE))
            elif len(matches) == 0:
                planes.append(torch.zeros(SIZE, SIZE))
                valid.append(torch.zeros(SIZE, SIZE))
            else:
                raise ValueError(f'Ambiguous mask for {image.name}: {matches}')
        rows.append((tensor_image(image, SIZE), torch.stack(planes), torch.stack(valid)))
    return rows


def train_lesions():
    train_rows = lesion_rows('a. Training Set')
    test_rows = lesion_rows('b. Testing Set')
    model = fit_segmentation(train_rows, 4, 12, MODELS / 'lesion_detection' / 'idrid.ts')
    return {'task': 'idrid-lesions', 'trainImages': len(train_rows), 'testImages': len(test_rows), 'metrics': score_masks(model, test_rows), 'channels': ['microaneurysms', 'hemorrhages', 'hardExudates', 'softExudates'], 'note': 'Soft-exudate files exist for only some images and those channels are ignored when absent. Neovascularization is not in IDRiD and is not predicted.'}


def disc_rows(split):
    import torch
    base = DATA / 'idrid' / 'A. Segmentation'
    images = sorted((base / '1. Original Images' / split).glob('*.jpg'))
    folder = base / '2. All Segmentation Groundtruths' / split / '5. Optic Disc'
    rows = []
    for image in images:
        matches = [path for path in folder.glob('*') if path.stem == image.stem or path.stem.startswith(image.stem + '_')]
        if len(matches) != 1:
            continue
        rows.append((tensor_image(image, SIZE), tensor_mask(matches[0], SIZE).unsqueeze(0), torch.ones(1, SIZE, SIZE)))
    return rows


def train_disc():
    train_rows, test_rows = disc_rows('a. Training Set'), disc_rows('b. Testing Set')
    model = fit_segmentation(train_rows, 1, 12, MODELS / 'optic_disc' / 'model.ts')
    return {'task': 'optic-disc', 'trainImages': len(train_rows), 'testImages': len(test_rows), 'metrics': score_masks(model, test_rows)}


def read_points(path):
    import csv
    points = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            image = (row.get('Image No') or '').strip()
            if not image:
                continue
            x = float(row['X- Coordinate'])
            y = float(row['Y - Coordinate'])
            points[image] = (x, y)
    return points


def train_landmarks():
    import torch
    from torch import nn
    root = DATA / 'idrid' / 'C. Localization'
    train_images = {path.stem: path for path in (root / '1. Original Images' / 'a. Training Set').glob('*.jpg')}
    test_images = {path.stem: path for path in (root / '1. Original Images' / 'b. Testing Set').glob('*.jpg')}
    train_disc = read_points(root / '2. Groundtruths' / '1. Optic Disc Center Location' / 'a. IDRiD_OD_Center_Training Set_Markups.csv')
    test_disc = read_points(root / '2. Groundtruths' / '1. Optic Disc Center Location' / 'b. IDRiD_OD_Center_Testing Set_Markups.csv')
    train_fovea = read_points(next((root / '2. Groundtruths' / '2. Fovea Center Location').glob('*Training*')))
    test_fovea = read_points(next((root / '2. Groundtruths' / '2. Fovea Center Location').glob('*Testing*')))

    def rows(images, discs, foveas):
        packed = []
        for name, path in sorted(images.items()):
            if name not in discs or name not in foveas:
                continue
            with Image.open(path) as image:
                width, height = image.size
            dx, dy = discs[name]
            fx, fy = foveas[name]
            target = torch.tensor([dx / width, dy / height, fx / width, fy / height], dtype=torch.float32)
            finite(target, 'reference landmarks', shape=(4,), probability=True)
            packed.append((tensor_image(path, 128).unsqueeze(0), target, width, height))
        return packed

    train_rows = rows(train_images, train_disc, train_fovea)
    test_rows = rows(test_images, test_disc, test_fovea)
    if not train_rows or not test_rows:
        raise RuntimeError(f'Landmark rows are empty (train {len(train_rows)}, test {len(test_rows)}). Data root is {DATA}.')
    print(f'landmarks training images {len(train_rows)} test images {len(test_rows)}', flush=True)
    model = localizer()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.MSELoss()
    model.train()
    for epoch in range(15):
        total = 0.0
        for image, target, _width, _height in train_rows:
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(image), target.unsqueeze(0))
            finite(loss, "training loss")
            loss.backward()
            optimizer.step()
            total += float(loss.detach())
        print(f'landmarks epoch {epoch + 1}/15 meanLoss {total / max(len(train_rows), 1):.4f}', flush=True)
    path = MODELS / 'localization' / 'model.ts'
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    model.eval()
    traced = torch.jit.trace(model, torch.zeros(1, 3, 128, 128))
    with path.open('xb') as stream:
        stream.write(traced.save_to_buffer())
    errors = []
    with torch.no_grad():
        for image, target, width, height in test_rows:
            prediction = model(image)[0]
            finite(prediction, "landmarks", shape=(4,), probability=True)
            scale = torch.tensor([width, height, width, height], dtype=torch.float32)
            errors.append(torch.linalg.vector_norm(((prediction - target) * scale).reshape(2, 2), dim=1))
    stacked = torch.stack(errors)
    return {'task': 'landmarks', 'trainImages': len(train_rows), 'testImages': len(test_rows), 'meanPixelError': {'opticDisc': float(stacked[:, 0].mean()), 'fovea': float(stacked[:, 1].mean())}, 'note': 'Error is Euclidean distance in original image pixels on the official IDRiD localization test set.'}


def main():
    global DATA, MODELS
    parser = argparse.ArgumentParser(description='Optional structure training; never activates application models.')
    parser.add_argument('--confirm', action='store_true')
    parser.add_argument('--data-root', type=Path, default=DATA)
    parser.add_argument('--runs-dir', type=Path, default=ROOT / 'services/ml/runs')
    args = parser.parse_args()
    if not args.confirm:
        print('Training not started; pass --confirm with local datasets.', file=sys.stderr)
        return 2
    DATA = args.data_root.resolve()
    if not DATA.is_dir():
        print(f'Missing dataset directory: {DATA}', file=sys.stderr)
        return 1
    MODELS = new_run(args.runs_dir, 'structures')
    import torch
    torch.manual_seed(42)
    inventory = {str(p.relative_to(DATA)): sha256_file(p) for p in DATA.rglob('*') if p.is_file()}
    write_json(MODELS / 'run.json', {'seed': 42, 'dataRoot': str(DATA), 'files': inventory, 'torchVersion': torch.__version__, 'segmentationSize': SIZE, 'landmarkSize': 128, 'epochs': {'vessels': 20, 'lesions': 12, 'disc': 12, 'landmarks': 15}, 'patientSeparation': 'not verified', 'configurationSourceSha256': sha256_file(__file__)})
    report = {'device': 'cpu', 'clinicallyValidated': False, 'dataRoot': str(DATA)}
    print(f'data root: {DATA}', flush=True)
    try:
        report['vessels'] = train_vessels()
        report['lesions'] = train_lesions()
        report['opticDisc'] = train_disc()
        report['landmarks'] = train_landmarks()
    except Exception as exc:
        print(f'NOT TRAINED: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    destination = MODELS / 'structures_eval.json'
    report['checkpoints'] = {str(p.relative_to(MODELS)): sha256_file(p) for p in MODELS.rglob('*.ts')}
    write_json(destination, report)
    print(json.dumps(report, indent=2))
    return 0

if __name__ == '__main__':
    sys.exit(main())
