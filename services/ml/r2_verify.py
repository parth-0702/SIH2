"""Check R2 artifacts and make a local, printable summary without rerunning the model."""
from pathlib import Path
from html import escape
import sys, json, csv, base64, io
import numpy as np
from PIL import Image
from sklearn.metrics import cohen_kappa_score, confusion_matrix
from safety import sha256_file
from calibration import softmax, metrics

run = Path(sys.argv[1])
def read(name):
    return json.loads((run/name).read_text())

def embed(path):
    kind = "png" if path.suffix == ".png" else "jpeg"
    return "data:image/"+kind+";base64,"+base64.b64encode(path.read_bytes()).decode()

def check(ok):
    if not ok:
        raise ValueError("Artifact mismatch")

meta, policy = read("classifier.meta.json"), read("policy.json")
check(sha256_file(run/"classifier.pth")==policy["checkpoint"]==meta["checkpointSha256"])
check(sha256_file(run.parent/"mixed.json")==read("run.json")["source"]["sha256"])
sets = read("../mixed.json")["splits"]
flat = sum(sets.values(),[])
check(len(set(r["sha256"] for r in flat))==len(flat))
cache = run/("logits-"+policy["checkpoint"])
parts = []
for name, title in [("messidor","Messidor-2"),("idrid_test","IDRiD")]:
    d = read(name+".json")
    with (run/(name+".csv")).open(newline="") as f:
        rows = list(csv.DictReader(f))
    check([r["id"] for r in rows]==[r["id"] for r in sets[name]])
    y = np.array([r["grade"] for r in sets[name]])
    check(np.array_equal(y,[int(r["truth"]) for r in rows]))
    z = np.stack([np.load(cache/(r["sha256"]+".npy")) for r in sets[name]]).astype(float)
    p = softmax(z/policy["temperature"])
    check(np.allclose(p,[[float(r["p"+str(i)]) for i in range(5)] for r in rows]))
    check(np.array_equal(p.argmax(1),[int(r["prediction"]) for r in rows]))
    check(np.isclose(cohen_kappa_score(y,p.argmax(1),weights="quadratic",labels=range(5)),d["qwk"]))
    tn,fp,fn,tp = confusion_matrix(y>=2,p[:,2:].sum(1)>=policy["referral"],labels=[False,True]).ravel()
    b = d["referableAtThreshold"]
    check([tn,fp,fn,tp]==[b[k] for k in ("tn","fp","fn","tp")])
    flags = p.max(1)<policy["reviewBelow"]
    check(np.array_equal(flags,[r["flag_for_review"]=="True" for r in rows]))
    for scores,key in [(z,"before"),(z/policy["temperature"],"after")]:
        check(np.isclose(metrics(scores,y)["ece"],d[key]["ece"]))
    def overlay(r):
        return run/(name+"_gradcam")/(r["id"].split("/")[-1]+".jpg")
    unchanged = []
    for row,source in zip(rows, sets[name]):
        with Image.open(overlay(row)) as im:
            im.load()
        with Image.open(source["image"]) as original:
            plain = io.BytesIO()
            original.convert("RGB").resize((380,380)).save(plain,format="JPEG",quality=92)
        if plain.getvalue()==overlay(row).read_bytes():
            unchanged.append(row["id"])
    print(name, "unchanged overlays", len(unchanged), flush=True)
    (run/(name+"_unchanged.json")).write_text(json.dumps(unchanged,indent=2))
    idx = p.max(1).argmin()
    example = rows[idx]
    print(title, len(rows), d["qwk"], b, d["before"], d["after"], int(flags.sum()), example["id"])
    parts.append(f"""
    <section><h2>{title} &middot; {len(rows)} held-out images</h2>
    <table><tr><th>QWK</th><th>Sensitivity</th><th>Specificity</th><th>Grade accuracy</th><th>Review flags</th></tr>
    <tr><td>{d['qwk']:.4f}</td><td>{tp/(tp+fn):.2%}</td><td>{tn/(tn+fp):.2%}</td><td>{d['accuracy']:.2%}</td><td>{flags.sum()}</td></tr></table>
    <p>Correct referrals {tp} · Missed referrals {fn} · False positives {fp} · True negatives {tn}</p>
    <p>R2 performance check <b>{'PASS' if d['performanceCheckOnly'] else 'FAIL'}</b> &nbsp; · &nbsp;
    ECE {d['before']['ece']:.4f} → {d['after']['ece']:.4f} &nbsp; · &nbsp; NLL {d['before']['nll']:.4f} → {d['after']['nll']:.4f}</p>
    <div><img width="68%" src="{embed(run/(name+'.png'))}" alt="Reliability before and after temperature scaling">
    <aside><img width="95%" src="{embed(overlay(example))}" alt="Grad-CAM overlay"><br>Lowest confidence · {p[idx].max():.1%}<br>
    Predicted grade {p[idx].argmax()} · Reference {y[idx]}<br>{escape(example['id'])}</aside></div>
    <p>{len(unchanged)} of {len(rows)} Grad-CAM files matched the unmarked image exactly.
    <a href="{name}_unchanged.json">Affected images</a></p>
    <p><a href="{name}.csv">Predictions</a> &nbsp; <a href="{name}.json">Metrics</a> &nbsp; <a href="{name}_gradcam/">Grad-CAM overlays</a></p></section>""")

html = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Netra Screen | R2 evaluation</title>
<style>body{{max-width:980px;margin:3% auto;padding:0 3%;font:16px/1.45 system-ui;color:#17344c}}section{{border-top:3px solid #087569;margin-top:2em;break-inside:avoid}}table{{border-collapse:collapse;width:100%;text-align:left}}td,th{{padding:8px;background:#eef6f5}}td{{font-size:1.25em}}div{{display:flex;align-items:center}}aside{{width:32%;font-size:13px;overflow-wrap:anywhere}}a,b{{color:#09695f}}small{{overflow-wrap:anywhere}}@media print{{body{{font-size:11px}}}}</style>
<h1>Netra Screen &nbsp; / &nbsp; R2 evaluation</h1>
<p>EfficientNet-B4 · Selected epoch {meta['bestEpoch']} of {len(meta['history'])} completed · Training 3,801 · Validation 772 · Calibration 758</p>
<p>Performance passes with QWK ≥ 0.80 or sensitivity ≥ 90%. Referable DR is defined here as grade 2–4.
Temperature {policy['temperature']:.5f}. Referral when summed probability ≥ {policy['referral']:.6f}.
Review flag below {policy['reviewBelow']:.2%} confidence, based on the lowest calibration quintile.</p>
<p>Both sources contributed to development. Exact file hashes are disjoint. Patient independence is unverified.
Review flags are offline predictions. Doctor queue delivery remains unverified. Research use only.</p>
{''.join(parts)}<small>Checkpoint SHA-256 · {policy['checkpoint']}</small></html>"""
(run/"R2-evaluation.html").write_text(html, encoding="utf8")
