# Netra-Screen confidence calibration

The bundled EfficientNet-B4 research model uses a temperature profile fitted on IDRiD. Calibration changes the distribution of five scores while preserving the predicted grade. It cannot fix an incorrect grade. Every eye requires independent doctor assessment.

## Held-out results

![Before and after temperature scaling on 101 held-out IDRiD photographs](IDRiD-reliability.png)

The diagram uses the configured checkpoint and its saved temperatures. Run
`services/ml/.venv/Scripts/python.exe services/ml/reliability.py` from the project
root with the official IDRiD grading folder under `data/idrid` to regenerate it.
The script checks that recalculated confidence matches the inference service's
scoring function. GPU rounding can slightly change the last digits in the table.

The model predicted the exact grade correctly on 41 of 101 test photographs. The mean adjusted confidence was still 11.87 percentage points above that observed accuracy. These results do not establish clinical suitability.

| Metric | Raw | Adjusted |
| --- | ---: | ---: |
| Mean top score | 74.68% | 52.46% |
| Exact-grade accuracy | 40.59% | 40.59% |
| Top-label expected calibration error | 36.52% | 18.47% |
| Multiclass Brier score | 0.8733 | 0.6720 |
| Negative log likelihood | 1.7493 | 1.3392 |

Expected calibration error (ECE) uses ten equal-width confidence bins. It averages the absolute difference between mean confidence and accuracy in each bin, weighted by sample count. The absolute reduction was 18.05 percentage points, or 49.43% relative to the raw score. Small samples and the choice of bins affect ECE.

## Data and selection

The checkpoint metadata records APTOS 2019 training. No file hashes overlapped with the checkpoint splits. The official IDRiD grading files contained 413 training and 103 test photographs. All members of six byte-identical pairs were excluded, including a pair across splits. Three pairs had conflicting grades. This removed 11 training images and one test image. The ML service quality gate excluded six further training images and one additional test image. These are classifier-level results, before the separate web intake filters. Patient identifiers were unavailable. Different images from one patient or re-encoded duplicates may remain across splits.

The training split supplied 396 usable images. Five-fold cross-validation with seed 42 selected the lowest out-of-fold negative log likelihood among pooled scaling and predicted-grade scaling with three shrinkage strengths. The selected penalty was 5. Groups with fewer than 20 predictions use the pooled temperature. The fit divides every logit for an image by the same positive temperature, chosen from its original predicted grade. The official test split was reserved for a single evaluation and activation check. Activation required lower ECE, Brier score and negative log likelihood together. No further tuning used the test scores.

[Profile and exact metrics](../services/ml/models/robust_efficientnet_b4_dr.calibration.json)

## Review flags

The workflow highlights any eye with a raw or adjusted top score below 60%, a gap below 12 percentage points between the two highest scores, or normalized entropy of at least 0.80. Entropy measures how widely the model spreads probability across the five grades. Scores below the configured 40% threshold receive a very-low-score flag. Passing image quality checks and receiving a low score now results in a saved case for review. A failed image quality check still requests a replacement. A model outage cannot create a fabricated grade.

The uncertainty rules flagged 68 of 101 test images, including 50 of the 60 incorrect grades. Ten errors were unflagged. The figures count images, not patients. The thresholds are engineering heuristics. The flags do not determine medical urgency or detect every unfamiliar image. The existing grade-based priority rule runs independently. Both kinds of flags place the case in the priority queue. A reviewer can inspect each eye's score, raw score, margin and entropy. Earlier cases retain their recorded scores.

## Reproducing the profile

Use the ML virtual environment from the repository root. The first command reads the official IDRiD grading directory and writes a private cache under the ignored tmp directory. Use new output names for a fresh run. Use --resume only for an interrupted run on the same dataset and preprocessing code.

```powershell
services/ml/.venv/Scripts/python.exe services/ml/collect_calibration.py "E:/B. Disease Grading" tmp/idrid-logits.jsonl
services/ml/.venv/Scripts/python.exe services/ml/calibration.py tmp/idrid-logits.jsonl tmp/idrid-profile.json
```

The service looks for a .calibration.json file beside the model with the same filename stem. It rejects a profile bound to another checkpoint. A missing or unapproved profile leaves the raw score explicitly uncalibrated. The health endpoint reports calibration after the first model load. Restart the ML and backend services after updating the code or profile. Validate on new patient-separated data from intended devices and sites before clinical use.
