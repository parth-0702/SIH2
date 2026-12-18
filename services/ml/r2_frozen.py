"""Load a frozen R2 model and reproduce its reserved predictions."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image
from safety import sha256_file


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_splits(sets, contract):
    # Compare with the split recorded when this checkpoint was trained.
    for key in ("train", "validation"):
        def identity(rows):
            return [(r["id"], r["sha256"], r["grade"]) for r in rows]
        if identity(sets[key]) != identity(contract[key]):
            raise ValueError("Training manifest mismatch: " + key)
    seen = {}
    for key, rows in sets.items():
        for row in rows:
            for field in ("sha256", "id", "patient_id", "proxy_group"):
                if row.get(field):
                    token = (field, row[field])
                    if seen.setdefault(token, key) != key:
                        raise ValueError("Split overlap: " + field)


def load_model(run, expected, device):
    import torch
    from inference import build_classifier
    weights = run / "classifier.pth"
    if sha256_file(weights) != expected:
        raise ValueError("Wrong model for these calibration parameters")
    model = build_classifier()
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    return model.requires_grad_(False).to(device).eval()


def image_tensor(path):
    from inference import build_transforms
    with Image.open(path) as image:
        return build_transforms()(image.convert("RGB"))


def collect(run, device, cached=False):
    import torch
    info = read(run / "run.json")
    manifest = run.parent / "mixed.json"
    if sha256_file(manifest) != info["source"]["sha256"]:
        raise ValueError("Manifest changed since training")
    sets = read(manifest)["splits"]
    meta = read(run / "classifier.meta.json")
    verify_splits(sets, info["contract"]["splits"])
    verify_splits(sets, meta["contract"]["splits"])
    digest = meta["checkpointSha256"]
    model = load_model(run, digest, device)
    print("Frozen checkpoint", digest, device, flush=True)
    cache = run / ("comparison-" + digest)
    cache.mkdir(exist_ok=True)

    def decode(row):
        if sha256_file(row["image"]) != row["sha256"]:
            raise ValueError("Image content changed: " + row["id"])
        return image_tensor(row["image"])

    data = {}
    with torch.inference_mode(), ThreadPoolExecutor(3) as workers:
        for name in ("calibration", "messidor", "idrid_test"):
            rows = sets[name]
            path = cache / (name + ".npz")
            if cached and path.exists():
                with np.load(path, allow_pickle=False) as f:
                    if f["hashes"].tolist() != [r["sha256"] for r in rows]:
                        raise ValueError("Cached image order changed")
                    scores = f["scores"]
                # Use the same batch shape because CUDA convolution kernels can differ.
                probe = model(torch.stack(list(workers.map(decode, rows[:8]))).to(device))
                np.testing.assert_allclose(scores[:8], probe.cpu().numpy(), atol=1e-4, rtol=1e-4)
            else:
                batches = []
                for i in range(0, len(rows), 8):
                    x = torch.stack(list(workers.map(decode, rows[i:i+8])))
                    batches.append(model(x.to(device)).cpu().numpy())
                    if i % 160 == 0:
                        print(name, i, "/", len(rows), flush=True)
                scores = np.concatenate(batches).astype(float)
                np.savez(cache / (name + ".tmp.npz"), scores=scores,
                         hashes=[r["sha256"] for r in rows])
                (cache / (name + ".tmp.npz")).replace(path)
            if scores.shape != (len(rows), 5) or not np.isfinite(scores).all():
                raise ValueError("Invalid logits")
            data[name] = scores, np.array([r["grade"] for r in rows])
    return digest, sets, data
