# External model contracts

CPU setup: install `torch torchvision` from https://download.pytorch.org/whl/cpu
and the remaining packages in `services/ml/requirements.txt` into your environment.
Set `ML_DEVICE=cpu` to explicitly force CPU. Run `python services/ml/app.py` from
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

Optional: `vessel_segmentation/model.ts` and `lesion_detection/model.ts`, trusted
TorchScript modules. Input: float32 RGB `[1,3,512,512]` in [0,1], no normalization.
Output: finite probabilities `[1,C,512,512]`, C=1 for vessels; C=4 for lesions in
order microaneurysms, exudates, hemorrhages, neovascularization. Export a wrapper
matching this contract if your architecture uses different preprocessing/logits.
Masks use threshold 0.5. Missing modules return `not_installed`; failures return
`error`, never empty detections presented as negative findings. No metrics are
available without reference annotations. These are integration interfaces, not
trained detectors. Optic-disc/fovea localization remains the existing MATLAB
candidate scaffold; no trained localization model is claimed.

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
