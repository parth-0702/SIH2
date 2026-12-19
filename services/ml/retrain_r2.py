"""Fine-tune the bundled model on IDRiD and compare on its official test split."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image

from calibration import METHOD, fit_temperature, metrics as calibration_metrics, scale, softmax
from datasets import collect
from inference import DRInferenceEngine, validate_model_metadata
from ml_config import BUNDLED_MODEL, LOCAL_MODEL_SELECTION, PROJECT_DIR
from quality import assess
from r2_frozen import verify_splits
from safety import sha256_file, write_json
from train_robust import fit, metrics, split_records


def prepare(root, baseline_metadata):
    records, _ = collect("idrid", root)
    if Counter(row["split"] for row in records) != {"train": 413, "test": 103}:
        raise ValueError("Expected the complete official IDRiD grading splits (413 train, 103 test).")
    baseline_hashes = {row["sha256"] for split in baseline_metadata["contract"]["splits"].values()
                       for row in split}
    for row in records:
        row["sha256"] = sha256_file(row["image"])
    counts = Counter(row["sha256"] for row in records)
    partitions = {"train": [], "test": []}
    for row in records:
        digest = row["sha256"]
        if row["split"] == "test" and digest in baseline_hashes:
            raise ValueError("Official test image overlaps the initialization checkpoint's data.")
        if counts[digest] > 1:
            continue
        with Image.open(row["image"]) as image:
            if assess(image.convert("RGB"))["status"] == "UNGRADABLE":
                continue
        partitions[row["split"]].append(row)
    splits, audit = split_records(partitions["train"], seed=42)
    splits["calibration"] = splits.pop("test")
    splits["test"] = partitions["test"]
    verify_splits(splits, splits)
    if {row["grade"] for row in splits["test"]} != set(range(5)):
        raise ValueError("Test set must cover all five grades.")
    return splits, audit


def predict(engine, rows, batch_size):
    import torch

    batches = []
    with torch.inference_mode():
        for start in range(0, len(rows), batch_size):
            tensors = []
            for row in rows[start:start + batch_size]:
                if sha256_file(row["image"]) != row["sha256"]:
                    raise ValueError(f"Image changed since split preparation: {row['id']}")
                with Image.open(row["image"]) as image:
                    tensors.append(engine.transform(image.convert("RGB")))
            inputs = torch.stack(tensors).to(engine.device)
            batches.append(engine.model(inputs).double().cpu().numpy())
    scores = np.concatenate(batches)
    if scores.shape != (len(rows), 5) or not np.isfinite(scores).all():
        raise ValueError("Expected finite logits for all five grades.")
    return scores, np.array([row["grade"] for row in rows])


def summary(scores, labels):
    result = metrics(labels, softmax(scores))
    grades = scores.argmax(1)
    severe = labels >= 3
    return {
        "accuracy": result["accuracy"], "qwk": result["qwk"],
        "referralSensitivity": result["referable"]["sensitivity"],
        "referralSpecificity": result["referable"]["specificity"],
        "severeGradeSensitivity": float((grades[severe] >= 3).mean()),
        "calibration": calibration_metrics(scores, labels),
        "confusionMatrix": result["confusionMatrix"],
    }


def activate(checkpoint):
    lock = LOCAL_MODEL_SELECTION.with_suffix(".lock")
    with lock.open("x"):
        pass
    temporary = LOCAL_MODEL_SELECTION.with_suffix(f".{uuid4().hex}.tmp")
    try:
        if LOCAL_MODEL_SELECTION.exists():
            raise FileExistsError(f"Local selection already exists: {LOCAL_MODEL_SELECTION}")
        temporary.write_text(checkpoint.relative_to(PROJECT_DIR).as_posix() + "\n", encoding="utf-8")
        temporary.replace(LOCAL_MODEL_SELECTION)
    finally:
        temporary.unlink(missing_ok=True)
        lock.unlink()


def main():
    import torch

    torch.set_num_threads(min(4, torch.get_num_threads()))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--idrid-root", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--prepare-only", action="store_true", help="Verify data and print split counts")
    parser.add_argument("--activate", action="store_true", help="Select a passing candidate for local ML startup")
    options = parser.parse_args()
    if min(options.epochs, options.batch_size) < 1 or (options.prepare_only and options.activate):
        parser.error("Use positive training settings and choose either --prepare-only or --activate.")
    try:
        import sklearn.model_selection
    except ImportError:
        parser.error("Install scikit-learn in the environment used to run this script.")
    if options.activate:
        if LOCAL_MODEL_SELECTION.exists() or os.getenv("MODEL_PATH"):
            parser.error("Local activation requires no active-model.txt and no MODEL_PATH override.")

    baseline_metadata = validate_model_metadata(str(BUNDLED_MODEL), sha256_file(BUNDLED_MODEL))
    splits, audit = prepare(options.idrid_root.resolve(strict=True), baseline_metadata)
    print("Image counts:", {name: len(rows) for name, rows in splits.items()}, flush=True)
    if options.prepare_only:
        return

    trainer = argparse.Namespace(
        dataset="IDRiD", runs_dir=PROJECT_DIR / "services/ml/runs/idrid_r2", seed=42,
        epochs=options.epochs, batch_size=options.batch_size, accumulate=4, patience=4,
        lr=0.0002, warmup_epochs=1 if options.epochs > 1 else 0,
        resume=None, fine_tune_from=BUNDLED_MODEL, random_init=False, evaluate_test=False,
        selection="qwk", referable_threshold=0.5, class_weighting="sqrt-balanced",
    )
    run = fit(trainer, {key: splits[key] for key in ("train", "validation")},
              {"IDRiDRoot": str(options.idrid_root.resolve())}, audit)
    ids = {key: [{"id": row["id"], "sha256": row["sha256"], "grade": row["grade"]}
                 for row in rows] for key, rows in splits.items()}
    write_json(run / "comparison-splits.json", ids)

    checkpoint = run / "classifier.pth"
    candidate = DRInferenceEngine(str(checkpoint))
    cal_scores, cal_labels = predict(candidate, splits["calibration"], options.batch_size)
    temperature = fit_temperature(cal_scores, cal_labels)
    scores, labels = predict(candidate, splits["test"], options.batch_size)
    before = calibration_metrics(scores, labels)
    after = calibration_metrics(scores / temperature, labels)
    calibrated = all(after[key] < before[key] for key in ("ece", "brier", "nll"))
    if calibrated:
        write_json(checkpoint.with_suffix(".calibration.json"), {
            "method": METHOD, "dataset": "IDRiD", "approved": True,
            "checkpointSha256": candidate.checkpoint_hash, "temperatures": [temperature] * 5,
            "inputFingerprint": hashlib.sha256(json.dumps(ids, sort_keys=True).encode()).hexdigest(),
            "testBefore": before, "testAfter": after, "clinicallyValidated": False,
        })
    candidate_hash = candidate.checkpoint_hash
    del candidate

    baseline = DRInferenceEngine(str(BUNDLED_MODEL))
    original, _ = predict(baseline, splits["test"], options.batch_size)
    if baseline.calibration:
        original = scale(original, baseline.calibration["temperatures"])
    base = summary(original, labels)
    new = summary(scores / temperature if calibrated else scores, labels)
    checks = {
        "referralSensitivityImproves": new["referralSensitivity"] > base["referralSensitivity"],
        "referralSpecificityMaintained": new["referralSpecificity"] >= base["referralSpecificity"],
        "severeGradeSensitivityMaintained": new["severeGradeSensitivity"] >= base["severeGradeSensitivity"],
        "accuracyMaintained": new["accuracy"] >= base["accuracy"],
        "gradeAgreementMaintained": new["qwk"] >= base["qwk"],
        "negativeLogLikelihoodMaintained": new["calibration"]["nll"] <= base["calibration"]["nll"],
    }
    passed = all(checks.values())
    report = {
        "scope": "Retrospective IDRiD comparison. Patient-level independence is unverified.",
        "testImages": len(labels), "baselineHash": baseline.checkpoint_hash,
        "candidateHash": candidate_hash, "baseline": base, "candidate": new,
        "candidateCalibrationApproved": calibrated, "checks": checks, "passed": passed,
    }
    write_json(run / "comparison.json", report)
    print(json.dumps(report, indent=2))
    print("Comparison:", run / "comparison.json", flush=True)
    if passed and options.activate:
        from gradcam import explain, render_attention_overlay
        del baseline
        candidate = DRInferenceEngine(str(checkpoint))
        with Image.open(splits["test"][0]["image"]) as image:
            rgb = image.convert("RGB")
        tensor = candidate.transform(rgb).unsqueeze(0).to(candidate.device)
        logits, grade, attention = explain(candidate.model, tensor)
        score = candidate.score_logits(logits)
        if grade != score["predictedClass"]:
            raise RuntimeError("Candidate score and Grad-CAM grade disagree.")
        render_attention_overlay(attention, source_image=rgb)
        activate(checkpoint)
        print("Candidate selected. Restart the local ML service to load it.", flush=True)


if __name__ == "__main__":
    main()
