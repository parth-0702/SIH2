"""Compare post-hoc calibration on a frozen five-grade EfficientNet-B4."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logsumexp
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import StratifiedGroupKFold

from calibration import fit_temperature, softmax
from r2_frozen import collect, image_tensor, load_model, read

METHODS = ("Original", "Platt", "Isotonic", "Temperature")


def margins(z):
    # Each score compares one grade against all other grades combined.
    return np.column_stack([z[:, k] - logsumexp(np.delete(z, k, axis=1), axis=1)
                            for k in range(5)])


def sigmoid_fit(x, target):
    # Platt's smoothed labels keep separable classes from getting infinite slopes.
    pos = int(target.sum())
    neg = len(x) - pos
    y = np.where(target, (pos + 1)/(pos + 2), 1/(neg + 2))
    design = np.column_stack((x, np.ones_like(x)))

    def objective(ab):
        s = design @ ab
        return np.mean(np.logaddexp(0, s) - y*s), design.T @ (expit(s)-y)/len(y)

    result = minimize(objective, [1., 0.], jac=True, method="L-BFGS-B")
    if not result.success:
        raise RuntimeError(result.message)
    return result.x.tolist()


def fit_maps(z, y):
    if set(y) != set(range(5)):
        raise ValueError("Calibration needs all five grades")
    params = {"Original": None, "Temperature": fit_temperature(z, y),
              "Platt": [], "Isotonic": []}
    for k, x in enumerate(margins(z).T):
        target = y == k
        params["Platt"].append(sigmoid_fit(x, target))
        iso = IsotonicRegression(out_of_bounds="clip").fit(x, target.astype(float))
        params["Isotonic"].append([iso.X_thresholds_.tolist(), iso.y_thresholds_.tolist()])
    return params


def apply_map(z, name, params):
    if name == "Original":
        return softmax(z)
    if name == "Temperature":
        return softmax(z/params[name])
    # Normalize one-vs-rest probabilities so all grades add to one.
    columns = []
    for x, (a, b) in zip(margins(z).T, params[name]):
        columns.append(expit(a*x+b) if name == "Platt" else np.interp(x, a, b))
    p = np.column_stack(columns)
    total = p.sum(1, keepdims=True)
    return np.divide(p, total, out=softmax(z), where=total > 0)


def measure(p, y):
    conf = p.max(1)
    correct = p.argmax(1) == y
    bins = np.minimum((10*conf).astype(int), 9)
    curve = []
    for b in np.unique(bins):
        mask = bins == b
        curve.append((float(conf[mask].mean()), float(correct[mask].mean()), int(mask.sum())))
    return {
        "ECE": sum(abs(x-yhat)*n for x,yhat,n in curve)/len(y),
        "Brier": float(np.mean(((p-np.eye(5)[y])**2).sum(1))),
        "LogLoss": float(-np.log(p[np.arange(len(y)),y].clip(1e-15,1)).mean()),
        "Accuracy": float(correct.mean()),
    }, curve


def select(z, y, rows):
    # Only calibration images participate in method selection.
    groups = [r.get("patient_id") or r.get("proxy_group") or r["sha256"] for r in rows]
    folds = StratifiedGroupKFold(5, shuffle=True, random_state=42)
    predictions = {m: np.zeros_like(z, dtype=float) for m in METHODS}
    for train, hold in folds.split(z, y, groups):
        params = fit_maps(z[train], y[train])
        for m in METHODS:
            predictions[m][hold] = apply_map(z[hold], m, params)
    losses = {m: measure(p, y)[0]["LogLoss"] for m,p in predictions.items()}
    return min(losses, key=losses.get), losses


def compare(run, device, cached):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    digest, sets, data = collect(run, device, cached)
    z, y = data.pop("calibration")
    selected, scores = select(z, y, sets["calibration"])
    profile = dict(checkpoint=digest, selected=selected, calibrationCVLogLoss=scores,
                   parameters=fit_maps(z, y))
    out = run/"comparison"
    out.mkdir(exist_ok=True)
    (out/"calibrators.json").write_text(json.dumps(profile, indent=2, allow_nan=False))
    print("Calibration-only choice", selected, scores)
    data = {"Combined": tuple(np.concatenate(pair) for pair in zip(*data.values())), **data}
    results = []
    for name, (z, y) in data.items():
        fig, ax = plt.subplots(figsize=(7.2, 6.2), layout="constrained")
        ax.plot([0,1],[0,1], "--", color="#888888", label="Perfect calibration")
        for m, color, marker in zip(METHODS, ["#505a72","#b94700","#7852aa","#007a70"], "os^D"):
            p = apply_map(z, m, profile["parameters"])
            values, curve = measure(p, y)
            results.append(dict(dataset=name, images=len(y), method=m, **values))
            print(name, m, values)
            x, observed, _ = zip(*curve)
            ax.plot(x, observed, marker=marker, color=color, label=f"{m}  ECE {values['ECE']:.3f}")
        label = {"Combined":"Combined", "messidor":"Messidor-2", "idrid_test":"IDRiD"}[name]
        ax.set(title=f"{label}   |   {len(y)} held-out images   |   10 bins",
               xlabel="Mean confidence in predicted grade", ylabel="Observed grade accuracy",
               xlim=(0,1.01), ylim=(0,1.01))
        ax.legend(loc="upper left")
        ax.grid(alpha=.15)
        fig.savefig(out/(name+".png"), dpi=160)
        plt.close(fig)
    with (out/"metrics.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)


def predict(run, path, method, device):
    import torch
    profile = read(run/"comparison/calibrators.json")
    model = load_model(run, profile["checkpoint"], device)
    with torch.inference_mode():
        z = model(image_tensor(path)[None].to(device)).cpu().numpy().astype(float)
    name = method or profile["selected"]
    p = apply_map(z, name, profile["parameters"])[0]
    print(json.dumps(dict(method=name, grade=int(p.argmax()), confidence=float(p.max()),
                          probabilities=p.tolist(), grade2plus=float(p[2:].sum())), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Run folder containing classifier.pth")
    parser.add_argument("--device", choices=["cuda","cpu"], default="cuda")
    parser.add_argument("--cached", action="store_true", help="Reuse trusted local comparison logits")
    parser.add_argument("--predict", type=Path, help="Score one image using saved parameters")
    parser.add_argument("--method", choices=METHODS, help="Override selected method for prediction")
    args = parser.parse_args()
    if args.predict:
        predict(args.run, args.predict, args.method, args.device)
    else:
        compare(args.run, args.device, args.cached)
