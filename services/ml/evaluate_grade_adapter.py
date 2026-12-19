"""Compare a train-only grade adapter against the frozen calibration cohort.

Offline analysis only. No model, profile or inference settings are written.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from calibration import metrics


def evaluate(rows, profile):
    fingerprint = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    if (profile["inputFingerprint"] != fingerprint or profile["dataset"] != "IDRiD"
            or any(r["checkpoint"] != profile["checkpointSha256"] for r in rows)):
        raise ValueError("Expected the exact audited calibration input and checkpoint")
    counts = Counter(r["sha256"] for r in rows)

    def arrays(split, expected):
        usable = [r for r in rows if r["split"] == split and counts[r["sha256"]] == 1
                  and r["quality"] != "UNGRADABLE"]
        if len(usable) != expected:
            raise ValueError("Unexpected evaluation cohort")
        return np.array([r["logits"] for r in usable]), np.array([r["grade"] for r in usable])

    train_x, train_y = arrays("train", profile["train"]["n"])
    model = GridSearchCV(
        make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        {"logisticregression__C": [0.01, 0.1, 1.0, 10.0]},
        cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="neg_log_loss",
        error_score="raise",
    )
    model.fit(train_x, train_y)
    test_x, test_y = arrays("test", profile["testAfter"]["n"])
    logits = model.decision_function(test_x)
    matrix = np.zeros((5, 5), dtype=int)
    np.add.at(matrix, (test_y, model.predict(test_x)), 1)
    return {
        "scope": "Exploratory reanalysis of the previously evaluated IDRiD split",
        "patientSeparationVerified": False, "clinicallyValidated": False, "deployed": False,
        "checkpoint": profile["checkpointSha256"], "train": len(train_y),
        "selectedC": model.best_params_["logisticregression__C"],
        "trainingCvNll": -model.best_score_, "baseline": profile["testAfter"],
        "candidate": metrics(logits, test_y), "truthRowsPredictedColumns": matrix.tolist(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logits", type=Path)
    args = parser.parse_args()
    path = Path(__file__).parent / "models/robust_efficientnet_b4_dr.calibration.json"
    records = [json.loads(line) for line in args.logits.read_text().splitlines()]
    print(json.dumps(evaluate(records, json.loads(path.read_text())), indent=2))
