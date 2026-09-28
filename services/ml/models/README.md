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

Optional TorchScript modules, already trained on the local DRIVE and IDRiD
files and scored in `structures_eval.json`: `vessel_segmentation/model.ts`,
`lesion_detection/idrid.ts`, `optic_disc/model.ts`, and `localization/model.ts`.
Vessel, lesion, and optic-disc input is float32 RGB `[1,3,512,512]` in [0,1].
Localization input is `[1,3,128,128]` and returns four normalized coordinates
(disc x, disc y, fovea x, fovea y). Lesion channels are microaneurysms,
hemorrhages, hard exudates, soft exudates. Neovascularization is not an output.
Hard exudates are shown on the exudates layer. Masks use threshold 0.5. On the
recorded evaluation that threshold produced no positive lesion pixels (Dice 0).
A probability below 0.5 is not reported as a confirmed absence. Missing modules
return `not_installed`; failures return `error`. These scores are not clinical
validation. The MATLAB file `public/matlab/retinaPipeline.m` remains a separate
heuristic scaffold and is not the Python inference path.

Override paths with MODEL_PATH, VESSEL_MODEL_PATH, LESION_MODEL_PATH environment
variables. Relative paths resolve from the project root regardless of working
directory. Restart the service after replacing classifier weights. Optional
modules reload when their modification time changes.

There is no verified public URL for `balanced_efficientnet_b4_dr.pth` in this
repository. Do not substitute a randomly initialized file. After APTOS is validated,
training is explicit and writes a real state dict only when you confirm it:

```sh
python services/ml/train.py --dataset aptos2019 --dry-run
python services/ml/train.py --dataset aptos2019 --root data/aptos2019-blindness-detection --confirm --epochs 15 --batch-size 2 --holdout-fraction 0.2 --output services/ml/models/balanced_efficientnet_b4_dr.pth --overwrite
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
