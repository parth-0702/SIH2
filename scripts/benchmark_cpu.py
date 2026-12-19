"""Time CPU grading, including QC and the Grad-CAM response, on bundled fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
TARGET = 3.0
FIXTURES = ("non_referable", "referable", "uncertain", "difficult")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "tmp/phase2-cpu-benchmark.json")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")

    checkpoint = ROOT / "services/ml/models/robust_efficientnet_b4_dr.pth"
    os.environ.update(ML_DEVICE="cpu", MODEL_PATH=str(checkpoint))
    sys.path.insert(0, str(ROOT / "services/ml"))
    from app import app
    from fastapi.testclient import TestClient
    import torch

    startup = time.perf_counter()
    with TestClient(app) as client:
        startup = round(time.perf_counter() - startup, 4)
        def predict(name):
            payload = (ROOT / "docs/audit-assets" / f"{name}-original.png").read_bytes()
            start = time.perf_counter()
            response = client.post("/predict", files={"file": (f"{name}.png", payload, "image/png")})
            elapsed = time.perf_counter() - start
            response.raise_for_status()
            result = response.json()
            if not result.get("attention", "").startswith("data:image/png;base64,"):
                raise RuntimeError("Prediction did not include a Grad-CAM overlay")
            return round(elapsed, 4)

        cold = predict(FIXTURES[0])
        samples = {name: [predict(name) for _ in range(args.repeats)] for name in FIXTURES}
    times = [value for results in samples.values() for value in results]
    with checkpoint.open("rb") as weights:
        checkpoint_digest = hashlib.file_digest(weights, "sha256").hexdigest()
    report = {
        "targetSeconds": TARGET,
        "scope": "CPU FastAPI /predict, image decode, QC, calibrated grade and Grad-CAM",
        "platform": platform.platform(),
        "cpu": os.getenv("PROCESSOR_IDENTIFIER") or platform.processor(),
        "torchThreads": torch.get_num_threads(),
        "checkpointSha256": checkpoint_digest,
        "startupSeconds": startup,
        "firstRequestSeconds": cold,
        "warmSecondsByFixture": samples,
        "warmMedianSeconds": statistics.median(times),
        "warmMaxSeconds": max(times),
        "warmAllUnderTarget": all(value < TARGET for value in times),
        "firstRequestUnderTarget": cold < TARGET,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output = json.dumps(report, indent=2) + "\n"
    args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0 if report["warmAllUnderTarget"] and report["firstRequestUnderTarget"] else 1


if __name__ == "__main__":
    sys.exit(main())
