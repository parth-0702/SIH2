# Optional research tooling

This directory contains the private classifier service used by the Flask application. The
verified robust EfficientNet-B4 checkpoint and its provenance metadata are stored under
`models/`. It does not change upload acceptance, urgency/referral rules, or write patient
records directly. The research dataset is not included.

## Setup and checks

Use a separate ML Python environment and install requirements.txt. Torch/torchvision are
optional for dataset/metric checks but required for model operations. The existing backend
environment and frontend dependencies are unchanged. Full tests also use httpx through
the existing FastAPI TestClient; install it in the research test environment if absent.

```powershell
python services/ml/validate.py status
python services/ml/validate.py dataset aptos2019 --root <local-dataset>
python -m unittest discover -s tests -p "*_test.py" -v
python tests/ml_contract.py
```

Dataset downloads are never implicit. In the ML environment, optional acquisition uses
`python -m pip install -r services/ml/requirements-download.lock`, then
`python services/ml/setup_aptos.py --download`. The lock records the separately verified
Windows/Python 3.14 downloader resolution. It does not replace requirements.txt.
No datasets were downloaded during integration.

## Dataset and resume identity

Validation records sample IDs when present, resolved paths, labels, patient identifiers,
exact file SHA-256 hashes and split membership. It rejects missing/corrupt files, empty data,
unknown splits/classes, duplicate paths/IDs and duplicate bytes across splits. Within-split
content duplication is counted. It cannot establish true patient identity, label correctness,
or detect re-encoded/near-duplicate images. Missing metadata is explicitly reported.

Classifier training validates all source splits first. A resume checkpoint must match the
whole source dataset manifest, derived training/holdout membership, class mapping,
EfficientNet-B4 configuration, preprocessing, optimizer, seed, learning rate, batch size and
epoch target. Paths are strict: relocating a dataset requires a new run. Missing, legacy,
completed or incompatible checkpoints fail; they never silently start over. Epoch RNG state
is restored. Cross-device/library bitwise reproducibility is not guaranteed.

```powershell
python services/ml/train.py --dataset aptos2019 --root <folder> --dry-run
python services/ml/train.py --dataset aptos2019 --root <folder> --confirm --epochs 5 --holdout-fraction 0.2
python services/ml/train.py --dataset aptos2019 --root <folder> --confirm --epochs 5 --holdout-fraction 0.2 --resume <prior-run/epoch-0002.pth>
```

Each confirmed run creates a unique directory under services/ml/runs (or --runs-dir).
Continuation also creates a NEW directory. run.json records identity/configuration;
epoch-NNNN.pth files are exclusive, preserved snapshots; classifier.pth and its .meta.json
contain final weights and results/hash. Existing files are never overwritten. Interrupted
writes may leave incomplete artifacts, which must not be treated as valid checkpoints.
Only trusted local checkpoints are accepted; classifier loading uses weights_only=True.

## Inference, evaluation and Grad-CAM

The default `MODEL_PATH` is the bundled robust checkpoint. Set `MODEL_PATH` only to switch
to another checkpoint and sidecar pair; `ML_DEVICE=cpu` forces CPU.
The classifier contract is RGB, resize 380x380, ImageNet normalization, EfficientNet-B4
with Dropout(0.4) and five outputs. No pretrained weights are fetched. Hashes identify file
bytes, not training provenance or clinical validity. Raw checkpoint authors must separately
supply evidence that their training preprocessing matches this contract.

```powershell
python services/ml/validate.py model --sample <image>
python services/ml/evaluate.py idrid --root <folder> --split test --output <new-report.json>
```

Evaluation records source identity and checkpoint identity; output files use exclusive
creation. Quality exclusions are listed and metrics cover accepted images only. Undefined
metrics are null. Finite-output utilities reject empty arrays, NaN/infinity, wrong shapes,
out-of-range probabilities and invalid normalization. No application threshold is changed.

`gradcam.explain(model, tensor, target_layer=None)` requires eval mode and gradients,
validates tensors, removes hooks even on failure and rejects maps without spatial signal.
The default target is features[-1]; another layer can be supplied. Attention is not a lesion
mask or validated explanation. The served overlay is clipped to the largest detected retinal
field before hotspot morphology; pixels outside that display-safety mask remain transparent.
This does not turn Grad-CAM into lesion segmentation or make it an input to the grade.
`quality.assess` and `quality.enhance` are optional heuristics;
they never replace services/backend/image_qc.py or alter original uploaded files.

The pre-existing local FastAPI bridge remains loopback-only when launched with app.py.
No frontend proxy or Flask route was added for it. It is an unauthenticated research service,
not a public API; do not expose it. Missing weights return 503. Future application activation
requires an explicit protected backend adapter, provenance storage and dashboard/PDF work.

## Optional structures

structures.py supports trusted TorchScript modules returning finite probability tensors:
vessels [1,1,512,512], lesions [1,4,512,512] (microaneurysms, hemorrhages, hard/soft exudates).
Inputs are RGB resized to 512 square and scaled to [0,1]. Configure VESSEL_MODEL_PATH and
LESION_MODEL_PATH. Missing modules return not_installed; incompatible modules return error.
Anatomy expects models/optic_disc/model.ts with [1,1,512,512] probabilities and
models/localization/model.ts with [1,4] normalized coordinates from 128-square inputs.
No artifacts are fabricated and no model is installed automatically.

Lesion-aware grading is deliberately reported as inactive. The optional IDRiD lesion model
is a segmentation research path only; this checkout has no versioned fused classifier,
preprocessing/provenance contract, or held-out comparison proving that lesion channels should
participate in the production grade. Production responses therefore set
`lesionAwareGrading: false` and do not imply otherwise.

`train_lesion_fusion.py` provides the disabled research path. It retains the raw classifier
logits and adds mean/peak values from the four verified lesion channels to a trainable fusion
head. It refuses an unverified lesion checkpoint, validates the complete IDRiD dataset before
training, evaluates only the official test split, and writes confusion matrix, per-grade
sensitivity/specificity/F1, macro-F1, quadratic weighted kappa, referable-DR and calibration
results to a new immutable run. Its output is never installed automatically:

```powershell
python services/ml/train_lesion_fusion.py --root <idrid-folder> `
  --lesion-model <structure-run/lesion_detection/idrid.ts> `
  --lesion-report <structure-run/structures_eval.json> --confirm
```

`python services/ml/train_structures.py --confirm --data-root <folder>` writes unique
research runs. It expects official DRIVE training/images and training/1st_manual plus
IDRiD A. Segmentation and C. Localization layouts. Missing data fails explicitly. Run
metadata records source hashes, configuration and seed; exported checkpoints are hashed.
Structure training does not support resume. TorchScript emits deprecation warnings on
Python 3.14; use a runtime supported by your PyTorch export stack for research training. Its fixed training schedules and image-level
splits are experimental; patient independence is not established. Missing annotations are
masked out; model quality cannot be assessed without actual datasets and evaluation.

## Boundaries

The archived demo UI, unauthenticated role switching, MATLAB downloads, historical model
performance statements, exploratory threshold tuning and duplicate demo reports were not
integrated. No database migration or frontend dependency change was needed. See ../../AUDIT.md
for the tests actually executed during this integration.

## Improved portable classifier training

Use [TRAINING.md](TRAINING.md) and [the GPU notebook](../../notebooks/dr_training.ipynb)
for pretrained B4 training with validation-based stopping, leakage checks, resumable
checkpoints, and fitting diagnostics. The original research trainer remains available.

A completed research checkpoint is available at
`services/ml/models/robust_efficientnet_b4_dr.pth` (best epoch 18) and is the service
default. Its sidecar is validated for hash, architecture, preprocessing, and class order
before weights are loaded. See TRAINING.md for measured held-out metrics and limitations.
Fair comparison output: `services/ml/models/checkpoint_comparison.json`.
