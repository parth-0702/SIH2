"""Audit actual ML endpoint responses on the calibration report's IDRiD test cohort."""
from collections import Counter
from pathlib import Path
import argparse
import base64
import io
import json
import numpy as np
from fastapi import UploadFile, HTTPException
from starlette.datastructures import Headers
from PIL import Image
from app import predict
from datasets import collect
from inference import get_inference_engine
from safety import sha256_file

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tmp/mc2"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=ROOT/"data/idrid/B. Disease Grading")
    dataset = parser.parse_args().dataset_root.resolve()
    OUT.mkdir(exist_ok=True, parents=True)
    engine = get_inference_engine()
    profile = engine.calibration
    if not profile or profile["dataset"] != "IDRiD":
        raise ValueError("Missing active IDRiD calibration")
    rows, _ = collect("idrid", dataset)
    hashes = [sha256_file(r["image"]) for r in rows]
    counts = Counter(hashes)
    used = {r["sha256"] for v in engine.model_metadata["contract"]["splits"].values() for r in v}
    if used.intersection(hashes) or Counter(r["split"] for r in rows) != {"train":413,"test":103}:
        raise ValueError("IDRiD split mismatch")
    results = []
    confusion = np.zeros((5, 5), dtype=int)
    for r, digest in zip(rows, hashes):
        if r["split"] != "test" or counts[digest] != 1:
            continue
        with r["image"].open("rb") as f:
            try:
                response = predict(UploadFile(file=f, filename=r["image"].name,
                                   headers=Headers({"content-type":"image/jpeg"})))
            except HTTPException as exc:
                if exc.status_code == 422 and isinstance(exc.detail, dict) and exc.detail.get("code")=="not_retinal_or_ungradable":
                    continue
                raise
        if not isinstance(response, dict):
            raise RuntimeError((r["image"].name,response.body))
        with Image.open(io.BytesIO(base64.b64decode(response["attention"].split(",")[1]))) as im:
            visible = int(np.count_nonzero(np.asarray(im.convert("RGBA"))[:,:,3] >= 128))
        if visible < 16 or response["checkpointSha256"] != profile["checkpointSha256"] or not response["calibrated"]:
            raise ValueError("Invalid model or attention map")
        confusion[r["grade"], int(response["predictedClass"])] += 1
        image = r["image"]
        item = dict(image=str(image.relative_to(ROOT if image.is_relative_to(ROOT) else dataset)), sha256=digest, truth=r["grade"],
                    visible=visible, prediction=response)
        (OUT/(r["image"].stem+".json")).write_text(json.dumps(item))
        results.append([r["image"].stem,visible,response["attentionLayer"],response["confidence"]])
        if len(results)%10==0:
            print(len(results),results[-1],flush=True)
    if len(results)!=profile["testAfter"]["n"]:
        raise ValueError("Incomplete cohort")
    (OUT/"audit.json").write_text(json.dumps(results))
    summary = {
        "checkpoint": profile["checkpointSha256"], "dataset": "IDRiD official test",
        "total": 103, "evaluated": len(results), "excluded": 103 - len(results),
        "exact_grade_correct": int(confusion.trace()),
        "exact_grade_fraction": float(confusion.trace() / confusion.sum()),
        "truth_rows_predicted_columns_0_to_4": confusion.tolist(),
    }
    (OUT/"metrics.json").write_text(json.dumps(summary, indent=2))
    print(summary)
    print("Validated",len(results),Counter(r[2] for r in results))


if __name__=="__main__":
    main()
