# Netra-Screen MC-2 Evaluation Report (R2)

**Active Checkpoint:** `services/ml/models/robust_efficientnet_b4_dr.pth`  
**SHA-256:** `70c4d541af43cd1f5ad2273abf557b5cea965b43ae0ddd934d97516f98e69e18`  
**Architecture:** `efficientnet_b4 Dropout(0.4)+Linear(1792, 5)` (`380×380` RGB, ImageNet normalization)  
**Clinical Status:** Research screening aid (`clinicallyValidated: false`); clinician review mandatory.

---

## 1. Held-Out Public Dataset Performance (APTOS 2019, `n = 701`)

Source: [robust_efficientnet_b4_dr.meta.json](../services/ml/models/robust_efficientnet_b4_dr.meta.json) (`bestEpoch: 18`, selected by validation macro F1).

| Metric | R2 Requirement | Achieved |
|---|---|---:|
| Quadratic Weighted Kappa (QWK) | ≥ 0.80 | **0.9109** |
| Referable-DR Sensitivity (`P(2..4) ≥ 0.50`) | ≥ 90.0% | **94.53%** |
| Referable-DR Sensitivity (argmax) | ≥ 90.0% | **93.80%** |
| Referable-DR Specificity (`P(2..4) ≥ 0.50`) | — | 93.68% |
| Referable-DR ROC-AUC | — | 0.9819 |
| 5-Class Accuracy | — | 84.59% |
| Macro F1 | — | 0.6840 |

---

## 2. Confidence Calibration (Temperature Scaling on IDRiD, `n = 101`)

Source: [robust_efficientnet_b4_dr.calibration.json](../services/ml/models/robust_efficientnet_b4_dr.calibration.json) (`method: "temperature-v1"`, `approved: true`, `cvNllSelection: "5.0"`).  
Reliability diagram: [IDRiD-reliability.png](IDRiD-reliability.png) (also shown in **Doctor Dashboard → Case Queue → Model reliability** via `src/components/ModelReliability.tsx`).

| Metric | Raw (`testBefore`) | Calibrated (`testAfter`) |
|---|---:|---:|
| Mean Top Confidence | 74.68% | **52.46%** |
| Top-Label ECE (10 bins) | 36.52% | **18.47%** |
| Negative Log Likelihood (NLL) | 1.7493 | **1.3392** |
| Multiclass Brier Score | 0.8733 | **0.6720** |
| Exact-Grade Accuracy | 40.59% | 40.59% |

*Disclosure:* Residual ECE after temperature scaling on IDRiD is `18.47%`; temperature scaling preserves predicted grades and does not fix misclassifications.

---

## 3. Grad-CAM Visibility & Fail-Closed Audit (IDRiD Test Cohort, `n = 101`)

Source: [services/ml/gradcam.py](../services/ml/gradcam.py), [services/ml/app.py](../services/ml/app.py), [services/ml/mc2_audit.py](../services/ml/mc2_audit.py).

- `explain_visible()` derives retina-bounded Grad-CAM (`retina_bounded_gradcam_v2`) and retries earlier feature blocks (`-1`, `-2`, `-3`) if retinal masking leaves fewer than `16` visible pixels (`alpha >= 128`).
- If no feature block produces a visible map, the service raises `NoSpatialSignal` and returns HTTP `503` instead of returning an empty heatmap.
- **Audit result (`tmp/mc2/audit.json`):** **101 / 101** IDRiD test images passed with visible overlays (`65` on layer `-1`, `36` on layer `-2`; visible pixel count range: `1,116` – `26,476`).

---

## 4. Automatic Doctor Review for Uncertain Cases

Source: [services/backend/app.py](../services/backend/app.py), [services/backend/config.py](../services/backend/config.py), [tests/mc2_demo.py](../tests/mc2_demo.py).

Cases with calibrated confidence `< 0.60` (`URGENT_CONFIDENCE_THRESHOLD`), very low confidence (`< 0.40`), top-2 margin `< 0.12`, normalized entropy `≥ 0.80`, or low raw confidence are flagged (`uncertainty.flagged = true`), marked `urgent = true`, logged with an `uncertainty_review` event, and sorted to the top of the assigned doctor's queue.

**Verified End-to-End Demo Case (`tmp/mc2/routing.json`):**
- **Image:** `IDRiD_002` (Predicted Grade `1` — Mild NPDR)
- **Confidence:** Raw `78.58%` → Calibrated `35.58%`
- **Trigger Reasons:** `very_low_score`, `close_grades`, `diffuse_probabilities`
- **Routing Outcome:** Automatically assigned to `Dr Demo` with `status: Pending`, `priority: true` (`pending_count = 1`), and isolated from unassigned doctors (`Dr Remote` `pending_count = 0`).
