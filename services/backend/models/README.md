# Connecting the trained retinal model

## Where to put the file

The backend currently expects this default path:

`E:\PROJECTS\SIH2\services\backend\models\efficientnet_b0_dr.pth`

The filename is an existing configuration default, not a requirement to train EfficientNet. Keep the actual architecture and format used by your training team. For another path or format, set `MODEL_PATH` in the terminal that starts the backend:

```powershell
$env:MODEL_PATH = 'E:\PROJECTS\SIH2\services\backend\models\your-trained-model.onnx'
services/backend/.venv/Scripts/python services/backend/app.py
```

This environment variable only supplies a path today. Copying weights here does **not** activate inference: `services/backend/model_service.py` still calls `_placeholder_predict`. Model files in this directory are ignored by Git.

## What the training team must provide

- Weights/export, framework and version, architecture definition if using a state dictionary.
- Exact input size, colour order, crop/resize method and normalization used in training.
- Output tensor meaning, class order and any calibrated decision thresholds.
- Evaluation results and a few de-identified reference inputs with expected outputs.
- The explanation method if generating heatmaps; a classifier alone does not provide a lesion heatmap.

## Integration point

Implement model loading and inference in `services/backend/model_service.py`, preserving the public `predict(image_path)` contract consumed by `services/backend/app.py`:

| Field | Required meaning |
| --- | --- |
| `grade` | Integer 0–4: No DR, Mild NPDR, Moderate NPDR, Severe NPDR, Proliferative DR, in that order. Map the trained class order explicitly. |
| `confidence` | Finite float from 0 to 1 with a documented interpretation. Do not assume a softmax score is calibrated confidence. |
| `heatmap_path` | Absolute path to a generated PNG, or an empty string if no valid explanation is available. Never reuse the synthetic gradient for real inference. |

Load the model once, use inference/evaluation mode, apply the training preprocessing exactly, and validate the outputs. In real-inference mode, missing weights or failed inference must return a clear service error rather than silently substitute synthetic predictions. Install and pin the runtime matching the trained export in `services/backend/requirements.txt`.

## Before switching the workspace to real results

1. Verify inference against reference inputs and the training team's evaluation results, including invalid images and unreadable files.
2. Check the grade mapping and urgency rules in `services/backend/config.py`; these rules currently also depend on the confidence score.
3. Add stored model/version and test-versus-real provenance per case before mixing new predictions with existing test cases. Existing synthetic cases must keep their labels.
4. Update model-status text in the landing page, role workspaces, shared result labels and PDF reports to match that stored provenance. Keep clinician review separate from model output.
5. Exercise login for both roles, image upload and quality checks, assignment, urgent/date filters, review/referral, report download and access permissions with the connected backend.

The submission and review workflows can be presented while training continues. A trained model file alone does not establish clinical validation or readiness for patient use.
