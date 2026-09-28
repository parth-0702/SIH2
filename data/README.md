# External datasets (downloaded locally, not committed)

Local inventory checked on this machine:

| Dataset | Role | What is present |
|---|---|---|
| APTOS 2019 `data/aptos2019-blindness-detection` | Five-class DR grading | 3,662 `train.csv` rows and 3,662 `train_images`. Grades: 0=1,805, 1=370, 2=999, 3=193, 4=295. Every training id has a PNG. 1,928 `test_images` have no diagnosis. `id_code` is an image id, not a patient id. The trainer holds out 20% of the labelled images by SHA-256. `validate.py dataset aptos2019 --root` this folder decoded 5,590 images with status PASS. Health also accepts `data/aptos2019`. |
| IDRiD `data/idrid` | Grading, lesions, disc, fovea | Disease grading: 413 training and 103 testing images, with retinopathy-grade CSVs. Segmentation: 54 training and 27 testing images. Training masks: microaneurysms 54, hemorrhages 53, hard exudates 54, soft exudates 26, optic disc 54. Testing masks: 27, 27, 27, 14, 27. Localization: 413/103 images and optic-disc and fovea centre files. Macular-edema risk is not used as a DR grade. Neovascularization masks are not in this download. |
| DRIVE `data/drive` | Vessel segmentation only | 20 training images, 20 manual vessel masks, 20 FOV masks. 20 test images and 20 test FOV masks. Official test vessel manuals are not in this copy. |
| Messidor-2 `data/Messidor-2` | External validation | The folder is empty. External validation pending — Messidor-2 access unavailable. |

Official sources from the SIH statement:

- APTOS 2019: https://www.kaggle.com/c/aptos2019-blindness-detection
- IDRiD: https://ieeedataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid
- DRIVE: https://drive.grand-challenge.org/
- Messidor-2: https://www.adcis.net/en/third-party/messidor2/

Download through these providers under their access conditions. No data is bundled.
The official Messidor-2 release provides image pairings but no DR ground-truth
annotations; obtain a documented compatible label source for external evaluation.
The official download requires an access request. Do not invent those labels.

Setup, without editing Python paths:

```sh
python services/ml/setup_aptos.py
python services/ml/validate.py dataset aptos2019
python services/ml/validate.py status
```

`setup_aptos.py` calls `kagglehub.competition_download('aptos2019-blindness-detection')`
and writes `data/aptos2019/source.json`. That file stores the directory kagglehub
returned on this machine. The loader searches that directory again; it does not
hard-code a Kaggle cache path or assume `train_images/*.png`. Credentials stay in
kagglehub's normal local authentication (`%USERPROFILE%\.kaggle\kaggle.json` or
`KAGGLE_API_TOKEN`). None are stored in this repository.

APTOS grades are integers 0–4 and use `shared/dr-grades.json` only. `id_code` is an
image id. The public files do not include a patient id, so patient-level separation
is not claimed. `sample_submission.csv` is ignored. Public `test.csv` has no
diagnosis; those images are checked for presence and readability but cannot be
scored. A `manifest.csv` in the dataset folder still overrides automatic discovery.

Place other downloads in `data/idrid`, `data/drive`, and `data/messidor2`, or set
DATA_ROOT. These are training/evaluation resources; running the application does
not require any dataset. The loader never combines datasets or changes existing
splits. Training reads APTOS or IDRiD `train` rows only and refuses DRIVE and
Messidor-2. It does not start unless you pass `--confirm`.

DRIVE: `drive/training/images/*.tif` and `drive/training/1st_manual/*_manual1.gif`,
with the corresponding `test` tree. An intermediate `DRIVE` folder is accepted.
This is vessel supervision, never five-class DR labels. If reference test masks
are unavailable, use a manifest for the annotated subset you actually possess.

IDRiD: a grading CSV with an image-name column and `Retinopathy grade` is read
when present. `Risk of macular edema` is never used as a DR grade. A lesion mask
is attached only when that image has a file in the matching folder. Hard and soft
exudate folders are not merged. Neovascularization is not invented; IDRiD does not
supply it here. A manifest remains valid and takes priority.

Messidor-2: put a `manifest.csv` in the dataset folder. The official image release
has no DR grades. Use split `external` so training will not consume it. The same
manifest also overrides automatic discovery for APTOS, IDRiD and DRIVE. Columns:

```csv
image,split,grade,vessel_mask,microaneurysms_mask,exudates_mask,hemorrhages_mask,optic_disc_mask
images/example.jpg,test,2,,,,,
```

Replace the example with actual annotations. Each row requires `image`, explicit
`split`, and either an integer DR `grade` 0–4 or one or more annotation mask paths.
Keep IDRiD grading and segmentation subsets in separate manifests/root folders
when appropriate. Missing mask annotations are unavailable, not negative masks.
Do not use macular-edema labels as DR grades or silently map other grading scales.
Record source, grading scale and patient-disjoint split provenance with your data.

Add an optional `patient_id` column when identifiers/pairings are available.
Validation rejects a patient appearing in multiple splits. Without identifiers,
patient-level independence cannot be verified; filenames alone are not proof.

Evaluate actual checkpoints (no training):

```sh
python services/ml/evaluate.py aptos2019 --split test --output evaluation.json
python services/ml/evaluate.py drive --task vessels --split test --output vessels.json
python services/ml/evaluate.py idrid --task lesions --split test --output lesions.json
```

APTOS needs an explicit held-out manifest to use `--split test`; its default labelled
archive is training data. Classification reports include all quality rejections,
coverage, five-class accuracy/confusion matrix, referable sensitivity/specificity,
precision/recall/F1 and rank-based ROC-AUC. Segmentation reports per-image Dice,
IoU, sensitivity and specificity only for annotated categories. Undefined ratios
are null. Missing assets fail explicitly. No benchmark performance is precomputed.

Run `python services/ml/validate.py dataset aptos2019` (or idrid, drive, messidor2).
`--root <folder>` selects a particular subset. Validation decodes one image at a
time, checks label ranges, every referenced mask, matching dimensions, duplicate
images and path containment. It performs no training or preprocessing. Required
Python dependencies are already listed in services/ml/requirements.txt.
