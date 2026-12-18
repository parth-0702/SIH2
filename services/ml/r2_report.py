"""Evaluate the locked R2 candidate. No changes to deployed models or clinical queues."""
import csv
import json
import numpy as np
import torch
from PIL import Image
from calibration import fit_temperature, softmax, metrics as calibration_metrics
from train_robust import metrics
from safety import sha256_file


def unique_test(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["sha256"], []).append(r)
    return [g[0] for g in groups.values() if len({r["grade"] for r in g}) == 1]


def infer(model, rows, folder=None, cache=None):
    from inference import build_transforms
    transform = build_transforms()
    results = []
    for i, r in enumerate(rows):
        if i % 40 == 0:
            print(folder.name if folder else "calibration", i, "/", len(rows), flush=True)
        if sha256_file(r["image"]) != r["sha256"]:
            raise ValueError(r["id"])
        saved = cache/(r["sha256"]+".npy") if cache else None
        overlay = folder/(r["id"].split("/")[-1]+".jpg") if folder else None
        if saved and saved.exists() and (not overlay or overlay.exists()):
            results.append(np.load(saved, allow_pickle=False))
            continue
        with Image.open(r["image"]) as image:
            rgb = image.convert("RGB")
        with torch.no_grad():
            features = model.features(transform(rgb).unsqueeze(0).cuda())
        features.requires_grad_(folder is not None)
        z = model.classifier(model.avgpool(features).flatten(1))
        if not torch.isfinite(z).all():
            raise ValueError("Invalid logits")
        results.append(z.detach().cpu().numpy()[0])
        if folder is not None:
            from gradcam import render_attention_overlay
            grad = torch.autograd.grad(z[0, z.argmax()], features)[0]
            cam = (grad.mean((2, 3), keepdim=True)*features).sum(1)[0].relu().detach()
            cam = (cam/cam.max().clamp_min(1e-12)).cpu().numpy()
            layer = render_attention_overlay(cam, source_image=rgb)
            Image.alpha_composite(rgb.resize(layer.size).convert("RGBA"), layer).convert("RGB").save(
                overlay, quality=92)
        if saved:
            tmp = saved.with_suffix(".tmp.npy")
            np.save(tmp, results[-1])
            tmp.replace(saved)
    return np.array(results, dtype=float), np.array([r["grade"] for r in rows])


def reliability(path, z, y, t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(10, 5), constrained_layout=True)
    for ax, scores, title in zip(axes, [z, z/t], ["Before scaling", "After scaling"]):
        p = softmax(scores)
        c, correct = p.max(1), p.argmax(1) == y
        bins = np.minimum((c*10).astype(int), 9)
        ax.plot([0,1], [0,1], "--", color="gray")
        for b in np.unique(bins):
            mask = bins == b
            ax.scatter(c[mask].mean(), correct[mask].mean(), color="#086769", s=20+150*mask.mean())
        ax.set(xlim=(0,1), ylim=(0,1), xlabel="Mean confidence", ylabel="Observed accuracy",
               title=f"{title}   ECE {calibration_metrics(scores,y)['ece']:.3f}")
    fig.suptitle(f"{path.stem}   |   {len(y)} images   |   10 equal-width bins")
    fig.savefig(path, dpi=160)
    plt.close(fig)


def report(run, sets):
    from inference import build_classifier
    checkpoint = run/"classifier.pth"
    model = build_classifier()
    model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True))
    model.cuda().eval()
    cache = run/("logits-"+sha256_file(checkpoint))
    cache.mkdir(exist_ok=True)
    z, y = infer(model, sets["calibration"], cache=cache)
    t = fit_temperature(z, y)
    p = softmax(z/t)
    # Highest threshold retaining at least 95% empirical sensitivity on calibration positives.
    positive = np.sort(p[y >= 2, 2:].sum(1))
    threshold = float(positive[len(positive)//20])
    policy = dict(checkpoint=sha256_file(checkpoint), temperature=t, referral=threshold,
                  reviewBelow=float(np.quantile(p.max(1), .20)), reviewPolicy="Lowest confidence quintile on calibration")
    (run/"policy.json").write_text(json.dumps(policy, indent=2))
    for name in ["messidor", "idrid_test"]:
        rows = unique_test(sets[name])
        folder = run/(name+"_gradcam")
        folder.mkdir(exist_ok=True)
        z, y = infer(model, rows, folder, cache)
        p = softmax(z/t)
        result = metrics(y, p, threshold)
        result.update(testDesign="Within-source holdout, patient independence unverified",
                      before=calibration_metrics(z, y), after=calibration_metrics(z/t, y),
                      excluded=len(sets[name])-len(rows), policy=policy, clinicallyValidated=False)
        counts = result["referableAtThreshold"]
        result["performanceCheckOnly"] = bool(result["qwk"] >= .80 or counts["tp"]/(counts["tp"]+counts["fn"]) >= .90)
        (run/(name+".json")).write_text(json.dumps(result, indent=2, allow_nan=False))
        with (run/(name+".csv")).open("w", newline="") as stream:
            w = csv.writer(stream)
            w.writerow(["id","truth","prediction","confidence","referable_probability","flag_for_review","p0","p1","p2","p3","p4"])
            for r, prob in zip(rows, p):
                w.writerow([r["id"],r["grade"],prob.argmax(),prob.max(),prob[2:].sum(),prob.max()<policy["reviewBelow"],*prob])
        reliability(run/(name+".png"), z, y, t)
        print(name, result["qwk"], counts, flush=True)


if __name__ == "__main__":
    import sys
    from pathlib import Path
    run = Path(sys.argv[1]).resolve()
    manifest = run.parent/"mixed.json"
    if sha256_file(manifest) != json.loads((run/"run.json").read_text())["source"]["sha256"]:
        raise ValueError("Split manifest changed")
    meta = json.loads((run/"classifier.meta.json").read_text())
    if sha256_file(run/"classifier.pth") != meta["checkpointSha256"]:
        raise ValueError("Checkpoint changed")
    print("Selected epoch", meta["bestEpoch"], torch.cuda.get_device_name(0), flush=True)
    report(run, json.loads(manifest.read_text())["splits"])
