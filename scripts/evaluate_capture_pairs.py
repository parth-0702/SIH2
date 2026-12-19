"""Measure 20 paired images locally. Print aggregate counts only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from evaluate_r1_retake import (
    _apply_blur, _apply_dark, _apply_overexposed, _apply_small_field,
    _encode_png, _load_bgr, check_quality,
)


def recorded_pairs(manifest):
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 20 or any(set(row) != {"before", "after"} for row in rows):
        raise ValueError("Expected 20 rows under before,after")
    root = manifest.resolve().parent
    for row in rows:
        paths = [(root / row[key]).resolve() for key in ("before", "after")]
        if any(not p.is_relative_to(root) or not p.is_file() for p in paths):
            raise ValueError("Both images must exist under the manifest directory")
        yield tuple(p.read_bytes() for p in paths)


def controlled_pairs(directory):
    transforms = (_apply_dark, _apply_blur, _apply_small_field, _apply_overexposed)
    files = sorted(path for path in directory.iterdir() if path.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if len(files) < 20:
        raise ValueError("At least 20 distinct originals required")
    for index, path in enumerate(files[:20]):
        source = _load_bgr(path)
        yield _encode_png(transforms[index % len(transforms)](source)), path.read_bytes()


def measure(pairs):
    seen = set()
    counts = {"rejected_both": 0, "accepted_both": 0, "recovered": 0, "worsened": 0}
    for before, after in pairs:
        for data in (before, after):
            digest = hashlib.sha256(data).digest()
            if digest in seen:
                raise ValueError("Repeated image bytes. Supply distinct captures.")
            seen.add(digest)
        first = check_quality(before)["passed"]
        second = check_quality(after)["passed"]
        key = ("accepted_both" if second else "worsened") if first else (
            "recovered" if second else "rejected_both")
        counts[key] += 1
    return {"pairs": sum(counts.values()), "rejected_before": counts["rejected_both"] + counts["recovered"],
            "rejected_after": counts["rejected_both"] + counts["worsened"], **counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest", type=Path, help="Local CSV of before,after image paths")
    group.add_argument("--controlled", type=Path, help="Folder of originals for synthetic degradation")
    args = parser.parse_args()
    if args.manifest:
        results = measure(recorded_pairs(args.manifest))
        results["source"] = "Supplied pairs. Collection conditions unverified."
    else:
        results = measure(controlled_pairs(args.controlled))
        results["source"] = "Controlled synthetic degradation on 20 distinct originals. No observed retakes."
    print(json.dumps(results, indent=2))
