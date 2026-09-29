# REAL-WORLD SYSTEM AUDIT

2026-09-29 · SIH26038 · reviewed from commit `5f7b666` with local audit fixes.

**Conclusion: this is a functioning research prototype, not a validated screening service.** Real weights and datasets now exist. The earlier missing-checkpoint assessment is obsolete. The principal blockers are demonstrated model errors, weak segmentation, unvalidated quality/triage policy, evaluation design, and absence of secure clinical operations.

## A. What is genuinely working

- Existing CUDA PyTorch packages import and run on the NVIDIA RTX 2050 after repairing the local virtual-environment launcher. No training or weight replacement was performed.
- The real EfficientNet-B4 checkpoint loads strictly; its SHA-256-derived version is `efficientnet-b4:f0b5e77c9de4a933`.
- 25 actual APTOS images were scored; four selected images completed multipart upload → server quality → model → genuine Grad-CAM → real optional structure modules → `awaiting_review`, through FastAPI TestClient.
- Uploaded bytes are retained. Real grading now consistently uses the original image, matching the existing training contract. Enhancement remains available for inspection.
- Browser code preserves AI grade separately from the human review. A report requires an approved review; the build and domain tests pass. This does not verify reviewer competence or authenticate a clinician.
- Missing models, corrupt files, unsupported MIME types and ungradable engineering fixtures produce explicit failures, not synthetic predictions.

## B. What is partially working

**Dataset inventory:** APTOS has 3,662 labelled training images and 1,928 unlabelled public-test images; counts by grade are 1,805 / 370 / 999 / 193 / 295. IDRiD grading has 413 training and 103 test images; combined grade counts are 168 / 25 / 168 / 93 / 62. DRIVE has 20 training and 20 test images; this copy has manual vessel masks for training only. Messidor-2 directory is empty. Inventory found no missing referenced image paths; this is not proof of label quality or patient independence.

APTOS IDs are image identifiers. No verified patient linkage, age/sex distribution or camera-stratified metadata was found in its public label tables. APTOS includes heterogeneous camera/clinic acquisitions, but that is not proof of coverage of rural portable cameras. [Official competition data](https://www.kaggle.com/competitions/aptos2019-blindness-detection/data).

IDRiD was collected at an eye clinic in Nanded, Maharashtra, with a Kowa VX-10 alpha camera and 50° field. It provides grading, segmentation and localization tasks. The local segmentation tree contains 54 train/27 test images; localization has 413/103. Microaneurysms, hemorrhages, hard/soft exudates and disc masks are supported; neovascularization labels are not supplied. Grading and segmentation image numbering/layouts differ: do not join them by unverified filename assumptions. Current generic grading loader omits ambiguous hard/soft exudates, while the structure-training loader accesses those distinct channels. It is not a complete unified segmentation evaluation loader. [Dataset authors’ description](https://idrid.grand-challenge.org/Data/).

DRIVE comes from a Dutch screening program, uses a Canon CR5 camera with 45° field, and contains 40 images, 7 showing mild early DR. This supports vessel research, not five-grade DR performance or Indian population generalization. [Official DRIVE description](https://drive.grand-challenge.org/).

Messidor-2 is unavailable locally. Its official release has paired-eye information but no DR ground-truth grades; a documented third-party label source would be needed. No external validation is claimed. [Official Messidor-2 source](https://www.adcis.net/en/third-party/messidor2/).

## C. What is unsafe or unreliable

1. **Clinical exclusion is not supported.** Saved 749-image evaluation has 96 false negatives among 318 referable images. A low predicted grade must not mean the person is clear of disease.
2. **Grade-4 failure:** the saved confusion matrix has zero predictions of grade 4. All 69 reference grade-4 images are undergraded, including 20 predicted below grade 2. In today's small sample, none of five grade-4 cases was graded correctly either.
3. **Lesion collapse:** saved lesion Dice and sensitivity are zero. All four newly inspected API cases again produced empty lesion masks. Empty masks are not absence of disease.
4. **Misleading evaluation design:** `referable_threshold.py` selected a so-called validation slice from images already used to fit the checkpoint. The final holdout also appears in both epoch-5 and epoch-15 reports, so it is not an untouched final test. The script now refuses ordinary execution; explicit exploratory execution carries prominent in-sample labels and a new timestamped filename. Existing evidence is retained.
5. **Weak quality gate:** color, brightness and gradient heuristics do not verify anatomy, visibility of lesions, artifacts, occlusion, camera suitability or out-of-distribution input. All 25 sampled images passed, and no naturally rejected image was found in a separate bounded search of 150 holdout images. Do not interpret `GOOD` as clinical gradability.
6. **Local-only trust boundary:** unauthenticated role switching, editable localStorage and downloadable HTML are unsuitable for a real clinical record. Review logs are not tamper-evident. There is no verified encryption-at-rest, retention enforcement, consent workflow, secure deployment, or compliance certification.

## D. Model performance

**Historical evidence, not recomputed over the full cohort today:** `services/ml/models/balanced_efficientnet_b4_dr.meta.json` reports n=749; accuracy 64.75%; referable sensitivity 69.81%; specificity 86.77%; precision 79.57%; F1 74.37%; ROC-AUC 0.9034; TP/TN/FP/FN = 222/374/57/96. This is an image-level APTOS development holdout with no verified patient separation. Sidecar metadata lacks a checkpoint hash; historical pairing is not cryptographically proven.

Epoch-5 sensitivity was 55.35%, specificity 94.43%, AUC 0.9283. Epoch-15 sensitivity increased while specificity and AUC decreased. Lower training loss does not establish better screening performance. Training starts from random initialization, uses class-weighted cross entropy, and applies no augmentation. No further training was run.

Stored threshold 0.30 reports sensitivity 88.68% and specificity 78.89% on that holdout. It misses both SIH targets and comes from in-sample tuning. It has **not** been applied to the application.

**Fresh, deliberately selected engineering sample:** five sorted holdout IDs per reference grade, n=25. Accuracy 56%; referable sensitivity/specificity 80%/80%; precision 85.71%; F1 82.76%; ROC-AUC 0.88; average precision 0.8790; ten-bin top-class ECE 0.1758. TP/TN/FP/FN = 12/8/2/3. Per-grade recall: 80%, 80%, 100%, 20%, 0%. These are arithmetic results for a small balanced case-finding sample, not prevalence-representative estimates, calibration validation or evidence of target achievement.

Stored segmentation results: DRIVE five-image training holdout Dice 0.2435, specificity 0.3909; IDRiD lesion Dice 0 and sensitivity 0 across 95 annotated channel/image measurements; disc Dice 0.3695; localization mean errors 618 px (disc) and 297 px (fovea). These are prior reports, not rerun benchmarks. DRIVE metrics include background outside the retinal field; FOV-aware evaluation remains necessary. Historical macro averages omit undefined denominators and should report their effective supports per metric.

## E. Failure analysis and real evaluation cases

Local evidence: `docs/audit-assets/case-results.json` and original/overlay PNGs. Images remain git-ignored; no dataset imagery was uploaded or committed.

- **Non-referable:** `022f820027b8.png`, reference 0 → predicted 0; quality GOOD; top score 97.86%; referable probability 1.24%. HTTP 200; real attention/structures; awaiting review. This one correct image establishes no negative-screening guarantee.
- **Referable:** `000c1434d8d7.png`, reference 2 → predicted 2; quality GOOD; top score 78.70%; referable probability 98.20%. HTTP 200; awaiting review. Horizontal flip changed predicted grade to 1 and referable probability to 35.48%.
- **Poor-quality:** no natural rejected example found in the bounded search. This case is **NOT VERIFIED**. Controlled dark/corrupt fixtures verify software rejection only; they are not represented as patient or dataset evidence.
- **Uncertain/borderline:** `0f882877bf13.png`, reference 3 → predicted 3; BORDERLINE; top score 32.08%; referable probability 75.37%. HTTP 200; awaiting review. This is the lowest-score case in the sample, not an established medical uncertainty cutoff.
- **Difficult:** `001639a390f0.png`, reference 4 → predicted 2; GOOD; top score 79.60%; referable probability 95.34%. Flip changed prediction to grade 1 and referable probability to 25.43%. It remains referable under the original image, but severity is wrong.

Additional false-negative examples: `03c85870824c.png`, 3→1 at 68.70% top score; `0c917c372572.png`, 3→1; `0ceb222f6629.png`, 4→1 despite summed referable probability 56.45%. False positives include `0231642cf1c2.png`, 0→2 at 61.56%, and `09935d72892b.png`, 1→2. Both had borderline quality. This association does not prove quality caused the errors.

**Failure cause not established.** Lack of augmentation, small minority classes, resizing loss and acquisition differences are hypotheses to investigate one at a time. No clinician adjudicated these dataset labels or images in this session. Every successful API case ended at `awaiting_review`; a real clinician decision was not fabricated.

## F. Explainability verification

Code captures actual `features[-1]` activations, differentiates the predicted-class logit, weights channels by spatially averaged gradients, applies ReLU and normalizes. Real API responses contain the matching target class and a computed heatmap. Original geometry is preserved in the viewer; enhancement is no longer silently used for grading.

Inspected overlays highlight some black peripheral background as well as retinal areas. Horizontal-flip prediction instability is demonstrated, but formal heatmap stability/faithfulness testing was not performed. Grad-CAM highlights regions associated with a prediction; it does not establish causal use of a lesion. Lesion correspondence and clinician usefulness are NOT VERIFIED. Mask/landmark models are computationally real but their saved performance does not justify clinical interpretation.

## G. Rural deployment and scale

The local Python service can process without internet once assets are installed. Four warm, serial TestClient requests took 2.63–3.54 seconds including optional CPU structures; this excludes network transfer, cold start and concurrent queues. CUDA was used for DR, CPU for TorchScript structures.

For an explicit planning assumption of 100,000 people/year, two eye images/person and 250 days/year: 800 images/day. At 3 MB/image, that is 2.4 GB/day and approximately 0.667 Mbps continuously over 8 hours before overhead/retries. A 0.1 Mbps shared link carries at most 120 such images/day, creating 680 images/day backlog. One reviewer at the simulation's assumed 30 seconds/image can process 960/day without breaks; at 60 seconds/image, capacity is 480/day. These are calculations, not measured clinical productivity. Image count must not be called patient count.

No durable job queue, retry/synchronization protocol, idempotency, outage recovery or failed-referral tracking exists. Browser storage retains only 12 cases, may exhaust quota on original images/masks, and is not a screening backlog. API work is serialized with a blocking lock and no bounded queue/backpressure. Client timeout does not guarantee cancellation of GPU work. Peak arrivals, recaptures, physician availability, two-eye aggregation and network outages are absent from the constant-rate model. MATLAB/Simulink was inspected, not executed.

## H. Clinical limitations

No clinical gradability study, prospective evaluation, external validation, demographic subgroup analysis, validated abstention threshold, confidence calibration, clinician heatmap-usefulness study, or evidence of referral/follow-up completion. DR photographs do not alone establish absence of other eye disease. All model results require human review; new software flags explicitly prohibit automatic screening clearance. No arbitrary clinical probability cutoff was introduced. The grade-2 referral convention remains unchanged and summed grades 2–4 are displayed separately.

## I. Changes implemented

- `services/ml/referable_threshold.py`: refuse misleading validation run; label exploratory mode; preserve prior outputs.
- `services/ml/structures.py`, `anatomy.py`: match training's bilinear resize; reject non-finite/out-of-range disc probabilities.
- `services/ml/datasets.py`, `train.py`: incomplete patient identifiers cannot earn a patient-disjoint PASS; future training records seed, split IDs, class weights, optimizer, learning rate, batch size and framework version. Legacy resume remains only partially reproducible.
- `services/ml/evaluate.py`, `inference.py`: preserve full score precision; add per-class metrics, tied-score average precision, reliability bins/ECE and false-positive/negative lists; refuse overwriting evaluation output.
- `services/ml/app.py`, `quality.py`: explicit human-review/no-clearance flags, probability-disagreement reasons, descriptive entropy, and raw quality measurements with limitations.
- `src/components/Screening.tsx`: grade original images, carry review reasons and input provenance, avoid claiming that checkpoint presence establishes readiness.
- `src/components/ClinicalReview.tsx`, `src/demo/domain.ts`, `report.ts`: show review evidence/reasons; real reviews need an entered reviewer; never substitute zero for missing fovea coordinates; record inference input.
- `src/demo/Store.tsx`: clamp workflow state after quality rejection.
- `services/ml/audit_cases.py`, `tests/audit_safety_test.py`: bounded real-image reproduction and targeted regressions.
- `.gitignore`: keep generated dataset imagery/local audit evidence out of Git. Local ignored `services/ml/.venv/pyvenv.cfg` repaired to the installed Python base; CUDA packages retained.

## J. Tests performed

Production TypeScript/Vite build and 8 domain tests PASS. Final Python discovery suite: 16 PASS, including architecture/Grad-CAM and three new audit safety tests. API MIME/corrupt/missing-model/recapture/enhancement tests PASS. Full image decoding/validation: IDRiD 516 images PASS and DRIVE 40 images with 20 training masks PASS; these checks do not verify annotations or patient separation. APTOS inventory covered all 5,590 image paths, but full-cohort decoding was not repeated. Syntax compilation PASS. Threshold script rejects ordinary execution with exit 2, as intended. Four real API image requests completed successfully; all 25 selected DR images ran real inference. The final human-review UI was inspected in code and built, not operated by a clinician or revalidated in a browser during this audit.

## K. Remaining blockers

Model quality and dataset validity, not missing DR weights, are the main blockers. Messidor-2 and independent reference labels are absent. Natural ungradable evaluation examples with expert labels, verified patient linkage, untouched validation/test cohorts, clinical review, secure service/storage, durable referral operations and field-network measurements are still needed. Authentication and database architecture were deliberately not invented in this audit.

## L. Recommended next engineering steps

1. Freeze current artifacts and label them research-only. Do not deploy a negative-screening clearance or interpret empty lesion masks as normal.
2. Establish patient/device-disjoint fit, calibration/threshold-validation and untouched evaluation cohorts with reproducible provenance. Resolve duplicate-image and label quality questions before changing training.
3. Investigate grade-4 collapse and orientation sensitivity on adjudicated examples. Change one training factor at a time; evaluate minority-class recall and false negatives rather than loss alone.
4. Fix segmentation training/evaluation at native-relevant resolution with valid annotation masks and FOV-aware metrics; preserve missing annotations as missing. Compare outputs visually to real references.
5. Validate camera-specific quality/abstention and referral policies with clinicians, then implement the agreed thresholds. Do not reuse the stored in-sample threshold.
6. Before any real-patient pilot, add authenticated clinical access, controlled storage/retention, durable work queues, auditable human decisions, referral tracking and operating-load tests.

The separate readiness artifact records 20 areas using VERIFIED / PARTIALLY VERIFIED / NOT VERIFIED / BLOCKED. No overall numerical score or clinical certification is assigned.
