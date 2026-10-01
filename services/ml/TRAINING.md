# Portable DR training

Open `notebooks/dr_training.ipynb` in Jupyter, Kaggle, or Colab. The notebook
launches `services/ml/train_robust.py` in a subprocess, so it uses exactly the
same implementation as local command-line training. Upload/clone this repository
alongside the notebook; model weights and retinal data are not bundled.

## What changed and why

The original `train.py` initializes B4 randomly, uses only deterministic resize
and normalization, defaults to five epochs, and evaluates its optional holdout
only at the end. It has no scheduler or validation-based stopping. These settings
do not establish whether the model underfits or overfits.

The existing local model metadata reports 64.75% accuracy on 749 images, severe
recall 7/44 (15.9%), and proliferative recall 0/69. These are historical metadata,
not independently reproduced measurements. No patient-level separation is claimed.
The new trainer does not claim a measured improvement before it is run.

The new recipe keeps the B4 five-logit head and the existing 380-square inference
preprocessing. It uses ImageNet initialization, two head-only warmup epochs,
conservative augmentation without random lesion crops, AdamW, lower backbone LR,
square-root class weighting from training counts only, label smoothing, gradient
clipping, LR reduction, and early stopping on validation macro F1. B4 was kept to
preserve checkpoint compatibility; a larger model is not automatically better.

BatchNorm running statistics stay frozen because accumulation does not make a
physical batch of one behave like a large batch for BatchNorm. CUDA mixed precision
and accumulation reduce memory needs. Default physical batch is 1, effective batch
16; no guarantee of fitting every GPU workload is made. Train and validation are
also scored in eval mode with the same unweighted cross-entropy and transforms.
The augmented weighted training objective is logged separately.

## Local RTX 2050 (4 GB)

Use Python 3.10–3.12 and a matching CUDA PyTorch/torchvision build. One known
compatible pair for Python 3.12 and the inspected NVIDIA driver is:

```powershell
.venv/Scripts/python.exe -m pip install torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
.venv/Scripts/python.exe -m pip install -r services/ml/requirements-training.txt
.venv/Scripts/python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available())"
.venv/Scripts/python.exe services/ml/train_robust.py --root data/aptos2019-blindness-detection --prepare-only
.venv/Scripts/python.exe services/ml/train_robust.py --root data/aptos2019-blindness-detection --batch-size 1 --accumulate 16 --confirm
```

If this virtual environment has no pip, use `uv pip install --python
.venv/Scripts/python.exe ...` instead. Installation and the first ImageNet weight
download need internet. Offline users should populate the PyTorch weights cache
first; the script fails rather than silently falling back to random weights.
`--random-init` is an explicit controlled baseline option.

## Kaggle and Colab

Enable a GPU accelerator. Keep the provided torch/torchvision pair if CUDA works.
Install the other training requirements using the notebook. Set `REPO_ROOT` to
the uploaded/extracted repository and `DATA_ROOT` to the folder containing
`train.csv` and `train_images`. Typical paths are `/kaggle/input/aptos2019-blindness-detection`
or `/content/aptos2019-blindness-detection`; actual mounted paths may differ.
The user must obtain the dataset and accept its terms. No credentials are embedded.
Set a writable output directory under `/kaggle/working` or mounted Google Drive.
For a larger GPU, try batch 4 and accumulation 4. Each microbatch must fit VRAM.
Only one GPU is used; multiple GPUs and distributed training are not implemented.

## Splits and interpretation

Only source `train` rows enter the approximate 60/20/20 train/validation/test split.
Official test, validation and external rows remain outside this workflow. Identical
image bytes with matching grades are deduplicated, conflicting labels are rejected,
and connected patient/duplicate groups stay together. Every partition must include
all five grades. Class proportions are approximate under group constraints.

Public APTOS supplies image IDs, not patient IDs. Patient-level independence cannot
be verified for this dataset. Exact-byte deduplication does not detect re-encoded
or near-duplicate images. This copy of APTOS also contains identical image bytes
that appear once in labelled `train_images` and again in unlabelled `test_images`
(about 140 pairs). Dataset validation reports that as non-labelled overlap and
does not treat it as labelled train/test leakage. Within labelled train rows,
byte-identical files with disagreeing grades are excluded entirely (no grade is
invented). Same-grade exact duplicates keep one copy. The robust trainer uses only
labelled train rows, then builds its own reserved validation/test partitions from
those rows. Provide reliable patient IDs through `manifest.csv` when available.
Keep Messidor-2 for external evaluation and never mix DRIVE vessel labels into DR
grading.

Validation selects the best epoch using macro F1. Accuracy, quadratic weighted
kappa, per-class precision/recall/F1, referable sensitivity/specificity/AUC,
confusion matrices, and loss are saved. Referable probability is always
`P(grade 2)+P(grade 3)+P(grade 4)`. `--referable-threshold` (default 0.5) scores
that probability for trainer reports only; it does not change the deployed
application's referable rule. Image size remains 380 to match
`inference.py`; do not train at a different resolution and expect drop-in loading.
Gap and low-score warnings are heuristic prompts to investigate, not certificates
that fitting is correct. Examine the notebook learning curves.
Low training and validation scores can reflect underfitting, noisy labels, domain
shift, or inadequate data. High training scores with declining validation performance
suggest overfitting. Stop/tune based on validation, not test performance.

Leave `--evaluate-test` off during recipe exploration. Add it only to the final
locked recipe to score the reserved test partition after best-epoch selection.
Repeated final runs reveal test results and must not become a tuning loop. For a
fair improvement claim, train a baseline on these same splits; the historical model
may have trained on part of the new test set, so its old score is not comparable.
Use independent external data before claiming generalization or clinical readiness.

## Artifacts and restart

Each run has a new directory containing `run.json`, per-epoch JSON metrics,
`classifier.pth` (best weights), `last.pth` (rolling resume checkpoint), and
`classifier.meta.json` (final report). The two rolling files are atomically replaced
inside the unique run directory; existing deployed model files are never replaced.
No full training run starts when the module is imported.

Resume an interrupted run using the same dataset bytes, seed and training settings:

```powershell
.venv/Scripts/python.exe services/ml/train_robust.py --root data/aptos2019-blindness-detection --batch-size 1 --accumulate 16 --resume services/ml/runs/robust-YOUR-RUN/last.pth --confirm
```

Resume restores model, best model, optimizer, scheduler, AMP scaler, torch/Python
RNG state and stopping history into a new run directory. Completed/early-stopped
runs cannot resume. NumPy is used deterministically for splitting, not stochastic
augmentation. Different GPU/software versions need not be bitwise reproducible.
Persist the run directory before a cloud session ends. `classifier.pth` loads with
the existing `inference.build_classifier()`; set `MODEL_PATH` explicitly after
reviewing validation and test results. This workflow does not activate it automatically.

## Completed robust run (research evaluation)

Run directory: `services/ml/runs/robust-20260930T111315-578c23cf`

Copied best weights (epoch 18, not the last epoch): `services/ml/models/robust_efficientnet_b4_dr.pth`

Deployed default is now `services/ml/models/robust_efficientnet_b4_dr.pth`.

Architecture and preprocessing match inference: EfficientNet-B4, Dropout(0.4)+Linear(1792,5),
380×380, ImageNet mean/std. ImageNet initialization, seed 42, batch 1, accumulate 16,
warmup 2, patience 6, referable threshold 0.5 for trainer reports. Early stop at epoch 24;
best checkpoint selected by validation macro F1 at epoch 18. SHA-256 of the copied file
matches the run `classifier.pth` and `last.pth`'s `bestModel` field.

Held-out test (701 images from the robust split; prototype/research metrics only):

| Checkpoint | Acc | Macro F1 | QWK | G0 R | G1 R | G2 R | G3 R | G4 R | Ref sens@0.5 | Ref spec@0.5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `balanced_efficientnet_b4_dr.pth` | 0.689 | 0.452 | 0.636 | 0.828 | 0.746 | 0.686 | 0.229 | 0.000 | 0.752 | 0.874 |
| `robust_efficientnet_b4_dr.pth` | 0.846 | 0.684 | 0.911 | 0.983 | 0.597 | 0.843 | 0.486 | 0.481 | 0.945 | 0.937 |

Referable rule for the table: `P(2)+P(3)+P(4) >= 0.5`. The API `referable` boolean remains
argmax grade ≥ 2; `referableProbability` is the probability sum. Grade 1 recall is lower on
the robust model than on the older checkpoint on this same test partition; grades 3 and 4
improved but remain incomplete. Fair comparison JSON: `services/ml/models/checkpoint_comparison.json`
(produced by `compare_checkpoints.py`). Patient-level independence cannot be verified for this dataset.
Not clinically validated.

Non-finite AMP gradients: the resumed run logged 6 skipped optimizer steps and completed.
That is handled, not proof that AMP instability is gone.

### Switching models without overwriting files

Default in `config.py` is the deployed robust checkpoint, so no `MODEL_PATH` override is
needed for normal operation:

```powershell
services/ml/.venv/Scripts/python.exe services/ml/app.py
```

To test a different compatible checkpoint locally, point to its `.pth` file:

```powershell
$env:MODEL_PATH = "services/ml/models/another_compatible_model.pth"
```

Restart the service after changing `MODEL_PATH`. Every deployed checkpoint must have a
matching `.meta.json` sidecar with its hash and inference contract.

References: [torchvision B4](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.efficientnet_b4.html),
[PyTorch mixed precision and accumulation](https://docs.pytorch.org/docs/main/notes/amp_examples.html).
