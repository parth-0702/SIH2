# External model contracts

CPU setup: install `torch torchvision` from https://download.pytorch.org/whl/cpu.
This machine's driver (CUDA 13.1) and RTX 2050 instead use the CUDA 13.0 build,
which includes Turing GPUs:

```sh
python -m pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
python -m pip install --force-reinstall --no-deps torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
```

The second command is required so pip does not keep a `+cpu` torchvision that
already satisfies `0.29.0`. Install the remaining packages in
`services/ml/requirements.txt` into the same environment. The service uses CUDA
when `torch.cuda.is_available()` is true. Set `ML_DEVICE=cpu` to force CPU.
The RTX 2050 has 4 GB of VRAM, so training needs a small batch. Run `python services/ml/app.py` from
that environment. Health reports presence/dependencies, never assumes a checkpoint
is loadable merely because its file exists. Real uploads preserve original bytes;
optional server enhancement applies median denoising, illumination normalization
and CLAHE, then rechecks quality. Enhancement is limited to a 1536-pixel long edge
for bounded working memory, preserving aspect ratio; original uploads remain intact.
Validate enhancement against model training.

Required for uploaded-image grading: `balanced_efficientnet_b4_dr.pth`, a trusted
PyTorch EfficientNet-B4 state dict (or dictionary containing `state_dict`). The
classifier must be Dropout(0.4) + Linear(1792, 5), in grade order 0–4. Input is RGB,
380×380, ImageNet normalization as defined in `../config.py`. No arbitrary pickle
or MATLAB `.mat` model is accepted. The checkpoint hash identifies its version.

Optional TorchScript modules. Input: float32 RGB in [0,1], no ImageNet
normalization. Masks use threshold 0.5. Missing modules return `not_installed`;
failures return `error`, never empty detections presented as negative findings.

- `vessel_segmentation/model.ts`: `[1,1,512,512]` vessel probability. Trained by
  `python services/ml/train_structures.py` on DRIVE training images. Official
  DRIVE test vessel masks are not in this download, so vessel scores are an
  image holdout of the 20 training images.
- `lesion_detection/model.ts`: four channels in the order microaneurysms,
  exudates, hemorrhages, neovascularization, if you supply that contract.
- `lesion_detection/idrid.ts`: used when `model.ts` is absent. Four channels:
  microaneurysms, hemorrhages, hard exudates (exposed as `exudates`), soft
  exudates. Neovascularization is not predicted; IDRiD has no such masks.
- `optic_disc/model.ts`: `[1,1,512,512]` optic-disc probability.
- `localization/model.ts`: input `[1,3,128,128]`, output four sigmoid values
  (disc x, disc y, fovea x, fovea y), normalized to the image.

`train_structures.py` trains these on CPU from IDRiD and DRIVE and writes
`structures_eval.json`. That file is the measured score, not a clinical claim.
MATLAB `retinaPipeline.m` still builds heuristic candidate masks and is separate
from these weights.

Override paths with MODEL_PATH, VESSEL_MODEL_PATH, LESION_MODEL_PATH environment
variables. Relative paths resolve from the project root regardless of working
directory. Restart the service after replacing classifier weights. Optional
modules reload when their modification time changes.

There is no verified public URL for `balanced_efficientnet_b4_dr.pth` in this
repository. Do not substitute a randomly initialized file. After APTOS is validated,
training is explicit and writes a real state dict only when you confirm it:

```sh
python services/ml/train.py --dataset aptos2019 --dry-run
python services/ml/train.py --dataset aptos2019 --confirm --epochs 5 --output services/ml/models/balanced_efficientnet_b4_dr.pth
```

`--dry-run` checks preprocessing, five logits and Grad-CAM shapes on random
weights and saves nothing. That output is not a screening result. APTOS has no
patient id, so a `--holdout-fraction` split is image-level and is not
patient-disjoint. DRIVE and Messidor-2 are refused as training sources.

`python services/ml/validate.py model --sample path/to/fundus.png` checks actual
loading, tensor output, server quality gate, Grad-CAM and installed mask modules.
Use an adequate, non-sensitive fundus sample. This is a compatibility check, not
clinical validation. The service never downloads models. Training runs only from
`train.py --confirm`.
