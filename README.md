# RETINAAI — SIH26038 demonstration workspace

The existing cinematic React / Three.js website now has a connected, locally persisted screening workflow. No database, accounts or Python setup is required for the guided demo.

## Run

```sh
npm install
npm run dev
```

Open http://127.0.0.1:5173. Build with `npm run build`; run calculation tests with `npm test` (Node 22.6+; tested with Node 24). The development and preview servers proxy `/ml` to the optional local Python service on port 5002.

## Five-minute demonstration

1. Open **Screening**. Enter a demonstration patient alias, eye and health centre.
2. Choose **2 · Moderate NPDR**, then **Load demo sample** and **Check image quality**.
3. Optionally **Enhance & recheck** to apply image processing. Continue to grading and **Analyze current case**.
4. Inspect original/enhanced views, attention, optic disc/fovea, vessels, microaneurysms, exudates, hemorrhages and new-vessel illustration layers. Explain that the synthetic sample's grade and overlays are a guided scenario.
5. **Enter clinician demo**, optionally change the final grade, enter review notes and **Approve & release**. The original AI grade remains unchanged. Download the HTML report, open it and use **Print / Save as PDF**.
6. Select **Patient reports** in the screening desk to show released reports and same-alias history. Switch back to **Health worker** to continue.
7. Load **Poor quality / recapture** and check quality. Analysis must remain blocked.
8. In **Simulation**, reduce shared bandwidth and run again. Inspect the bottleneck, backlog and annual capacity; export JSON/CSV.
9. Open **Validation**, load synthetic data or import your own labelled CSV, inspect the confusion matrix, sensitivity, specificity and calibration error. Pin a baseline before evaluating a second dataset.

## What works and what remains

| SIH26038 area | Delivered in this website | Remaining for a complete validated PS implementation |
|---|---|---|
| Image adequacy | Real pixel-based focus, illumination and field heuristics; rejection and recapture feedback | Camera-specific calibration and clinical validation |
| Enhancement | Browser denoising, illumination normalization, tile-based clipped histogram equalization and quality recheck | Validate against field images and MATLAB reference outputs |
| Structures / lesions | Every named structure is selectable on synthetic examples; MATLAB candidate-mask scaffold | Trained/validated fovea, vessel and lesion segmentation, hemorrhage classification, sub-pixel microaneurysm and new-vessel detection |
| Five grades | Five guided scenarios; optional EfficientNet-B4 interface from supplied ZIP | Compatible weights and independent held-out evaluation |
| Explainability | Synthetic attention/evidence overlays; optional real Grad-CAM implementation; separate original and clinician grades | Real-model execution, clinician usefulness evaluation and confidence calibration |
| Reports / review | Timestamped approval or recapture, notes, review timer, downloadable annotated HTML, print/PDF through browser | Secure clinical authentication and durable shared backend |
| Rural capacity | Adjustable acquisition, bandwidth, image size, processing, workers and review capacity; exports | Real operational inputs and field validation |
| MATLAB / Simulink | Downloadable MATLAB processing scaffold and Simulink .slx builder accepting exported scenario JSON | MATLAB execution and model verification; no MATLAB executable was found here |
| Validation | CSV importer, five-class confusion matrix, referable sensitivity/specificity, accuracy, ECE, baseline comparison | Benchmark cohorts, matched protocols, confidence intervals and proof of >90% sensitivity / >85% specificity |

The official SIH page returned HTTP 403 during research. Requirement wording was read from the community-maintained archive at https://sih2026.vuce.in/ps/SIH26038; verify it against the official statement before submission.

## Data and demo roles

Cases persist in this browser under `retina-demo-v2`; the latest 12 are retained. Uploaded images retain their original bytes; optional server enhancement is bounded to 1536 pixels on the long edge. Use synthetic/non-sensitive data only. Storage failures are surfaced. JSON export includes the image and case history. Reset removes this demo's records after an in-app confirmation. This is not production storage, account authentication or a medical system. The patient view filters to approved cases; the role picker is explicitly a presentation tool, not a security boundary.

## Optional trained-model service

`services/ml/inference.py`, `config.py` and the base dependency list were reused from `Diabetic_Retinopathy-main (2).zip`. The ZIP contains no model checkpoint. Its MongoDB/authentication backend was not copied into the demo because the demo runs without external services; the case lifecycle and separate clinician decision follow its workflow.

To enable real uploaded-image grading, supply your trusted compatible five-class EfficientNet-B4 state dict:

```powershell
python -m venv services/ml/.venv
services/ml/.venv/Scripts/python -m pip install -r services/ml/requirements.txt
# Default checkpoint: services/ml/models/balanced_efficientnet_b4_dr.pth
services/ml/.venv/Scripts/python services/ml/app.py
```

Alternatively place it at `services/ml/models/balanced_efficientnet_b4_dr.pth`. Class indices must be 0–4 in the order No DR, Mild, Moderate, Severe, Proliferative, from `shared/dr-grades.json`. Architecture and preprocessing must match the original training. Weights are loaded with `weights_only=True`. No public download URL for that checkpoint is recorded here. `services/ml/train.py --confirm` can train one from validated APTOS or IDRiD labels; it does not run on startup. `/health` reports APTOS, DR, vessel and lesion files as AVAILABLE or MISSING. AVAILABLE means the file was found, not that inference was verified. `/predict` returns an error if dependencies or weights are absent, and it returns recapture instead of a grade when server-side quality is UNGRADABLE. Uploaded images are processed locally by this service only when Analyze is pressed. Demonstration samples stay behind an explicit checkbox and never supply the grade for an uploaded image. The bridge returns final-feature Grad-CAM from that forward pass and uncalibrated probabilities. Browser overlays use the same aspect ratio as the original image; the model input is resized to 380×380. Do not expose this unauthenticated demo service publicly.

APTOS setup is `python services/ml/setup_aptos.py`, then `python services/ml/validate.py dataset aptos2019`. Details are in `data/README.md`.

## MATLAB and Simulink

`public/matlab/retinaPipeline.m` uses Image Processing Toolbox for enhancement and candidate masks. Supply a compatible trained SeriesNetwork/DAGNetwork with Deep Learning Toolbox for classification and `gradCAM`; the PyTorch checkpoint cannot be passed directly to MATLAB. Candidate masks are not validated segmentation. No fovea or neovascularization predictions are fabricated.

In MATLAB with Simulink, call `buildWorkflow` or `buildWorkflow('workflow-scenario.json')`. It generates and saves a uniquely named `.slx` capacity model and simulates cumulative reviews and backlog over operating hours. Printed outputs are images per day, acquisition, bandwidth capacity, inference throughput, reviewer capacity, transmission time, bottleneck, utilization, annual completed screenings, and backlog. The default scenario (24 centres, 40 images each, 2 Mbps, 3 MB images, 4.2 s inference, 1 worker, 4 reviewers at 30 s, 8 hours, 250 days) completes 960 images/day and 240,000/year, with acquisition as the bottleneck. These equations match `src/demo/domain.ts`. `matlab` is not installed here, so Simulink runtime execution is not verified. The browser simulator is.

## Measured DR evaluation

Checkpoint `services/ml/models/balanced_efficientnet_b4_dr.pth` is the 15-epoch EfficientNet-B4 run (CUDA, RTX 2050, batch size 2, learning rate 1e-4, ImageNet normalization, no enhancement). The same SHA-256 image holdout is 2,913 training images and 749 holdout images. APTOS `id_code` is not a patient id, so this is not a patient-disjoint split. A copy of the earlier 5-epoch run is `balanced_efficientnet_b4_dr_epoch5.pth`. The 15-epoch weights are also copied to `balanced_efficientnet_b4_dr_epoch15.pth`.

Holdout, argmax grade, referable = predicted grade 2, 3, or 4:

| Run | Accuracy | Referable sensitivity | Specificity | Precision | F1 | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| 5 epochs | 0.6849 | 0.5535 | 0.9443 | 0.8800 | 0.6795 | 0.9283 |
| 15 epochs | 0.6475 | 0.6981 | 0.8677 | 0.7957 | 0.7437 | 0.9034 |

15-epoch referable counts at argmax: tp 222, tn 374, fp 57, fn 96. Predicted-class counts on the holdout were 310, 160, 248, 31, 0. Grade 4 was never the argmax (recall 0, support 69). Grade 3 recall was 0.159 (7 of 44). `referable_threshold.py` chose threshold 0.30 by maximum Youden J on 718 validation images (digest in [0.2, 0.4)), not on the holdout. Validation at 0.30: sensitivity 0.8836, specificity 0.7559. That threshold applied once to the 749-image holdout: sensitivity 0.8868, specificity 0.7889, precision 0.7560, F1 0.8162. ROC-AUC is 0.9034 and does not depend on the threshold. No grid point from 0.05 to 0.95 met sensitivity > 0.90 and specificity > 0.85 together on the validation slice, so the threshold was not adjusted to chase the target. Target not yet achieved. The API `referable` flag remains argmax grade 2–4; `referableProbability` is P(2)+P(3)+P(4). Confidence is the maximum class probability and has not been clinically calibrated. This is not clinical validation. External validation pending — Messidor-2 access unavailable. Another training run was not started: holdout accuracy and ROC-AUC were lower at 15 epochs than at 5, and the validation curve has no joint-target operating point.

Structure modules, from `services/ml/models/structures_eval.json` (CPU, not clinically validated): DRIVE vessel holdout of 5 training images, Dice 0.243, IoU 0.139, sensitivity 0.976, specificity 0.391 (official test manuals absent). IDRiD lesions on the official test set, Dice 0.0 at probability 0.5 (empty positive masks). Optic disc Dice 0.369, IoU 0.277, sensitivity 0.944, specificity 0.861 (n=27). Localization mean pixel error on the official IDRiD test set: optic disc 618, fovea 297.

## Verification

Production build and TypeScript checks pass. Eight automated tests cover referable metrics, missing-class denominators, CSV validation, calibration endpoints, all five demo probability distributions, bandwidth/review/processing bottlenecks, and conservation of throughput/backlog. Python service files pass syntax compilation. MATLAB/Simulink execution is not verified because `matlab` is not installed.

Browser verification: synthetic upload/check/enhance/grading; clinician grade override preserves the original prediction; approval and patient report visibility; persistence after reload; poor-quality and non-fundus rejection; evidence toggles; CSV confusion matrix; bandwidth slider produces 120 completed and 840 backlog/day; 390px mobile layout has no horizontal overflow; no browser console errors observed. Approved HTML reports were downloaded and found on disk. The optional API contract covers health, unsupported type, corrupt images, ungradable recapture, missing-model response, and enhancement (`python tests/ml_contract.py`). A real fundus inference check is recorded separately and is not clinical validation.

## Asset integration update

Model contracts and drop-in paths: [services/ml/models/README.md](services/ml/models/README.md).
Dataset layouts and manifests: [data/README.md](data/README.md).
The shared five-class mapping is `shared/dr-grades.json`. Relative model/data
paths resolve from the repository root. `/predict` now applies server-side quality
checks before loading the classifier: GOOD/BORDERLINE continue; UNGRADABLE returns
422 with recapture feedback and no prediction. Quality remains heuristic. Existing
browser enhancement is retained; enhanced images preserve their aspect ratio.
The service does not automatically apply new preprocessing incompatible with the
classifier's training contract. Validate the optional enhancement
choices against your training before using real field images.

Responses persist checkpoint version, server quality and optional mask results in
cases/reports. Optional TorchScript masks are shown only when actually computed;
missing/error status is explicit. Grad-CAM remains model-derived and scores remain
uncalibrated. No performance targets have been claimed as achieved.

Checks (use your Python environment with requirements.txt installed):

```sh
npm test
npm run build
python tests/ml_contract.py
python tests/datasets_test.py
python services/ml/validate.py dataset aptos2019
python services/ml/validate.py model --sample path/to/fundus.png
```

API contract tests additionally require `httpx`. The dataset tests use tiny generated
fixtures and do not require downloads. Actual model inference and MATLAB/Simulink
must still be verified with supplied assets/runtimes. Earlier browser verification
above describes the original demo; it is not a new UI verification of this update.
