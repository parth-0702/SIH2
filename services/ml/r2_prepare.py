"""Prepare research-only R2 splits from the local grading distributions."""
import csv
import json
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from safety import sha256_file
from train_robust import split_records

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "services/ml/runs/r2_gpu"


def records(source, labels, images, extension):
    files = {p.name: p for p in images.glob("*") if p.is_file()}
    rows = []
    with labels.open(encoding="utf-8-sig", newline="") as f:
        for row in list(csv.reader(f))[1:]:
            if not row or not row[0].strip():
                continue
            name = row[0].strip() + extension
            grade = int(row[1])
            if grade not in range(5) or (source == "messidor" and row[3] != "1"):
                raise ValueError(row)
            rows.append(dict(id=source+"/"+name, grade=grade, image=str(files.pop(name))))
    if files or not rows:
        raise ValueError((source, len(files), len(rows)))
    print(source, len(rows), Counter(r["grade"] for r in rows), flush=True)
    return rows


def prepare():
    from sklearn.model_selection import train_test_split
    data = ROOT / "data"
    a = data / "aptos2019-blindness-detection"
    i = data / "idrid/B. Disease Grading"
    m = data / "Messidor-2"
    dev = records("aptos", a/"train.csv", a/"train_images", ".png")
    dev += records("idrid", next(i.glob("2. Groundtruths/a*.csv")), i/"1. Original Images/a. Training Set", ".jpg")
    tests = {
        "idrid_test": records("idrid_test", next(i.glob("2. Groundtruths/b*.csv")), i/"1. Original Images/b. Testing Set", ".jpg"),
        "messidor": records("messidor", m/"messidor_data.csv", next(m.rglob("preprocess")), "")
    }
    def digest(row):
        row["sha256"] = sha256_file(row["image"])
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(digest, sum(tests.values(), [])))
    held = {r["sha256"] for rows in tests.values() for r in rows}
    print("Held-out unique hashes", len(held), flush=True)
    # Reuse conflict exclusion, then stratify the unique development images by source and grade.
    groups, audit = split_records(dev)
    unique = sum(groups.values(), [])
    clean = [r for r in unique if r["sha256"] not in held]
    audit["removedExternalOverlap"] = len(unique)-len(clean)
    def split(rows, frac):
        return train_test_split(rows, test_size=frac, random_state=42,
            stratify=[(r["id"].split("/")[0]+str(r["grade"])) for r in rows])
    train, rest = split(clean, .30)
    val, cal = split(rest, .5)
    splits = dict(train=train, validation=val, calibration=cal, **tests)
    print(audit, {k:len(v) for k,v in splits.items()}, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/"manifest.json").open("x") as f:
        json.dump(dict(audit=audit, splits=splits), f, indent=2)


if __name__ == "__main__":
    prepare()
