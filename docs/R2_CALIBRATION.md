# R2 calibration on a frozen model

Run from the project root in PowerShell. Use the existing ML environment on this computer.
For a clean environment install a compatible pair of torch and torchvision for your hardware,
then install the remaining packages below. Use --device cpu on machines without CUDA.

~~~powershell
$py = "services/ml/.venv/Scripts/python.exe"
& $py -m pip install -r services/ml/requirements-training.txt scipy
$run = "services/ml/runs/r2_gpu/robust-20261218T140638-345e91db"
& $py services/ml/r2_calibrate.py $run
~~~

This command loads classifier.pth, classifier.meta.json, run.json and the parent
mixed.json. Keep the original manifest and its local image paths intact. Weights,
images, caches and run records are local and excluded from Git. The model is in
evaluation mode with gradients disabled. No network weights are fitted or saved.

The split is preserved because a fresh random split could put training images into
the test set. Both training records and the manifest hash must match. The code
checks image IDs, file hashes, recorded patient IDs and proxy groups across splits.
Exact duplicates are excluded. Patient identity and re-encoded duplicates cannot
be verified from these labels. The original 3,801 training and 772 validation
images are excluded from calibration and testing. The 758 calibration images
fit post-processing only. The 318 Messidor-2 and 103 IDRiD test images were
previously evaluated. These are retrospective within-source results.

## Outputs and reuse

The comparison directory contains metrics.csv, Combined.png, messidor.png,
idrid_test.png and calibrators.json. Keep the JSON with the matching classifier.pth.
Prediction needs only those two files, the Python environment and this source tree.
The script checks the weights against the SHA-256 in the JSON. Prediction uses
the selected map by default. To request a particular method add --method
Original, Platt, Isotonic or Temperature.

~~~powershell
& $py services/ml/r2_calibrate.py $run --predict "data/idrid/B. Disease Grading/1. Original Images/b. Testing Set/IDRiD_094.jpg"
& $py services/ml/r2_calibrate.py $run --cached
& $py tests/r2_calibrate_test.py
~~~

Use --cached only for trusted comparison files from this run. It checks row order
and a fresh batch of model predictions per partition. Omit it for full image verification.

## Interpretation

The four candidates include unchanged softmax, Platt sigmoids with smoothed
targets, isotonic regression, and one positive temperature fitted on logits.
Platt and isotonic use each grade's log odds against the other grades and
renormalize the five outputs. Isotonic falls back to raw softmax if all outputs
are zero. Only temperature guarantees preservation of the top grade.
The method with lowest out-of-fold log loss in five grouped calibration folds is
selected before scoring test outcomes. Parameters are then fitted on all 758
calibration images. Test metrics are never used by the selector.

Lower is better for all three calibration metrics. ECE compares top-grade
confidence with accuracy in ten equal-width bins weighted by image count.
Multiclass Brier is the mean sum of squared errors across five probabilities.
Log loss uses natural logs and a probability floor of 1e-15. Combined results
pool individual test images. Scores describe grade confidence, not calibration
of a binary referral decision. Revalidate thresholds before changing any
screening workflow. No clinical configuration or doctor queue is changed.

## Existing research pipeline

r2_prepare.py and r2_mixed.py create new split manifests in sequence for a
fresh data workspace. Do not regenerate manifests for an existing checkpoint.
Start-R2.cmd is a separate Windows training entry point and is unnecessary
for calibration. It accepts --initial with a compatible checkpoint or --resume
with a trusted local last.pth. Monitor-R2.cmd reads its log. r2_report.py and
r2_verify.py accept a completed run directory for the original temperature-only
evaluation and Grad-CAM audit.
