"""Extend the frozen development split with grouped Messidor-2 partitions."""
import json
import numpy as np
from r2_prepare import OUT
from safety import sha256_file


def prepare_mixed():
    original = OUT/"manifest.json"
    data = json.loads(original.read_text())
    sets = data["splits"]
    unique = {}
    for r in sets["messidor"]:
        if unique.setdefault(r["sha256"], r)["grade"] != r["grade"]:
            raise ValueError("Conflicting Messidor duplicate")
    rows = sorted(unique.values(), key=lambda r: r["id"])
    # Conservative proxy groups. No official exam identifiers in local CSV.
    previous = -100
    for r in rows:
        name = r["id"].split("/")[1]
        if name.startswith("IM"):
            number = int(name[2:8])
            if number - previous > 2:
                start = number
            previous = number
            group = "sequence-"+str(start)
        else:
            group = "date-"+name.split("_")[0]
        r["proxy_group"] = group
    groups, idx = np.unique([r["proxy_group"] for r in rows], return_inverse=True)
    counts = np.zeros((len(groups), 7))
    for i, r in zip(idx, rows):
        counts[i,r["grade"]] += 1
        counts[i,5+int(r["proxy_group"].startswith("date"))] += 1
    # Choose by distribution alone, without any model predictions.
    target = np.array([.60,.10,.10,.20])[:,None]*counts.sum(0)
    rng = np.random.default_rng(42)
    best = np.inf
    for _ in range(20000):
        assignment = np.searchsorted([.6,.7,.8], rng.random(len(groups)))
        actual = np.array([counts[assignment==j].sum(0) for j in range(4)])
        if actual.min() == 0:
            continue
        loss = (((actual-target)**2)/target).sum()
        if loss < best:
            best, chosen = loss, assignment
    sets["messidor"] = []
    for j,key in enumerate(["train","validation","calibration","messidor"]):
        part = [r for r,i in zip(rows,idx) if chosen[i]==j]
        sets[key].extend(part)
        print(key, len(part), np.bincount([r["grade"] for r in part]), "total",len(sets[key]))
    allrows = sum(sets.values(),[])
    assert len({r["sha256"] for r in allrows}) == len(allrows)
    assert len({r["id"] for r in allrows}) == len(allrows)
    assert len(groups) == sum(len({r["proxy_group"] for r in v if "proxy_group" in r}) for v in sets.values())
    data["audit"].update(baseManifest=sha256_file(original), messidorDuplicatesRemoved=1744-len(rows),
        grouping="Date for dated PNGs, sequences with gaps up to 2 for IM JPGs. Patient independence unverified.",
        messidorRole="Within-source holdout", seed=42)
    with (OUT/"mixed.json").open("x") as f:
        json.dump(data,f,indent=2)


if __name__ == "__main__":
    prepare_mixed()
