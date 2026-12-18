"""Reproduce the configured grader's reliability diagram without refitting."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import numpy as np
from PIL import Image
from calibration import metrics, scale, softmax

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "services/ml/runs/default-reliability.json"


def evaluate():
    import torch
    from datasets import collect
    from inference import DRInferenceEngine
    from quality import assess
    torch.set_num_threads(3)
    engine = DRInferenceEngine()
    if not engine.calibration or engine.calibration["dataset"] != "IDRiD":
        raise ValueError("An approved IDRiD temperature profile is required")
    print(engine.checkpoint_hash, engine.device, flush=True)
    records, _ = collect("idrid", ROOT / "data/idrid/B. Disease Grading")
    if Counter(r["split"] for r in records) != {"train":413, "test":103}:
        raise ValueError("Expected official grading split")
    hashes = [hashlib.sha256(r["image"].read_bytes()).hexdigest() for r in records]
    counts = Counter(hashes)
    used = {r["sha256"] for part in engine.model_metadata["contract"]["splits"].values() for r in part}
    if used.intersection(hashes):
        raise ValueError("Checkpoint data overlap")
    rows = []
    with torch.inference_mode():
        for r, digest in zip(records, hashes):
            if r["split"] != "test" or counts[digest] != 1:
                continue
            with Image.open(r["image"]) as im:
                rgb = im.convert("RGB")
            if assess(rgb)["status"] == "UNGRADABLE":
                continue
            logits = engine.model(engine.transform(rgb)[None].to(engine.device))
            pred = engine.score_logits(logits)
            rows.append([r["grade"], logits[0].cpu().tolist(), pred["confidence"]])
            if len(rows) % 20 == 0:
                print(len(rows), flush=True)
    if len(rows) != engine.calibration["testAfter"]["n"]:
        raise ValueError("Test population changed")
    CACHE.parent.mkdir(exist_ok=True, parents=True)
    CACHE.write_text(json.dumps(dict(profile=engine.calibration, rows=rows)))
    print("Saved", len(rows), flush=True)


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    data = json.loads(CACHE.read_text())
    profile = data["profile"]
    y, logits, observed = map(np.asarray, zip(*data["rows"]))
    adjusted = scale(logits, profile["temperatures"])
    np.testing.assert_allclose(softmax(adjusted).max(1), observed, atol=1e-7)
    np.testing.assert_array_equal(logits.argmax(1), adjusted.argmax(1))
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 6.6))
    fig.subplots_adjust(left=.095, right=.97, top=.73, bottom=.21, wspace=.22)
    ink = "#142f47"
    fig.text(.055,.923,"DR grading reliability",fontsize=23,weight="bold",color=ink)
    fig.text(.055,.867,f"EfficientNet-B4   /   IDRiD test set   /   {len(y)} images   /   {int(sum(logits.argmax(1)==y))} correct grades",fontsize=12,color="#41576b")
    for ax,z,title,color in zip(axes,(logits,adjusted),("Before scaling","After temperature scaling"),("#ad5020","#007768")):
        values = metrics(z,y)
        print(title, values)
        p = softmax(z)
        c = p.max(1)
        correct = p.argmax(1) == y
        bins = np.minimum((10*c).astype(int),9)
        ax.set_axisbelow(True)
        ax.grid(color="#e3eaed")
        ax.plot([0,1],[0,1],"--",color="#687e8d",lw=1.5)
        for b in np.unique(bins):
            mask = bins==b
            x, a = c[mask].mean(), correct[mask].mean()
            ax.vlines(x,min(x,a),max(x,a),color=color,alpha=.45,lw=2)
            ax.scatter(x,a,s=36+mask.sum()*6,color=color,edgecolors="white",zorder=4)
        ax.set_title(title+"\nECE "+format(values["ece"],".2%"),loc="left",color=color,weight="bold",fontsize=13,pad=10)
        ax.set(xlim=(-.028,1.028),ylim=(-.034,1.034),xlabel="Mean confidence")
        for axis in (ax.xaxis,ax.yaxis):
            axis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(colors=ink,length=0,pad=6)
        for spine in ax.spines.values():
            spine.set_visible(False)
    axes[0].set_ylabel("Observed grade accuracy",color=ink)
    fig.text(.055,.083,"Each dot represents a nonempty 10% confidence bin. Larger dots represent more images.",fontsize=10,color=ink)
    fig.text(.055,.043,"The dashed line marks perfect calibration. Dots below it indicate overconfidence.",fontsize=10,color=ink)
    fig.savefig(ROOT/"docs/IDRiD-reliability.png",dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    evaluate()
    plot()

