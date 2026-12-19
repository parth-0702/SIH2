# Netra-Screen | Submission guide

**Can a health worker get a usable retinal image to an available specialist and return a reviewed result to the patient?** Follow one demonstration case across roles. Track the same case ID throughout. Use synthetic patient details and a permitted retinal example.

[Local setup and accounts](../README.md#quick-start) · [Verification commands](QUALITY_GATES.md) · [Patient app setup](../patient_app/README.md) · [Model results](calibration.md)

## Local verification on 18 December 2026

[Run snapshot](verification-snapshot.json) · [Automated checks](../.github/workflows/verify.yml)

The Windows working tree passed 49 web tests, 211 Python tests including six live integration checks with zero skips, and 39 Git-tracked Flutter tests. The web production build, Flutter analysis and separate model contract also passed. These are software checks. They do not measure clinical performance. Use the latest CI run for a later revision.

## What to inspect

| Question | Implementation | Reproducible evidence |
| --- | --- | --- |
| What happens with poor capture or a repeated eye? | [Image checks](../services/backend/image_qc.py) and [duplicate detection](../services/backend/duplicate_eye.py) | [Blur and non-retinal inputs](../tests/image_qc_test.py), [mirrored pair and per-eye review](../tests/bilateral_test.py) |
| Is inference real? | [FastAPI inference](../services/ml/app.py), [backend validation](../services/backend/model_service.py) | [CPU checkpoint regression](../tests/ml_contract.py), [unavailable service and malformed output](../tests/model_service_test.py) |
| What if the nearest doctor is busy? | [Distance and queue policy](../services/backend/routing.py), [transfers](../services/backend/transfers.py) | [Location cases](../tests/routing_patient_location_test.py), [transfer races and timeouts](../tests/transfer_case_test.py) |
| Who can see the result? | [Doctor workspace](../src/pages/Doctor.tsx), [report endpoint](../services/backend/app.py) | [Pending report restrictions](../tests/public_report_pending_test.py), [real GridFS, cross-doctor denial and reviewed PDF](../tests/mongo_integration_test.py) |
| What continues after review? | [Patient API](../services/backend/patient_api.py), [Flutter client](../patient_app/lib/main.dart) | [Consent and handoff](../tests/patient_handoff_test.py), [mobile recovery](../patient_app/test/reliability_test.dart) |
| How is uncertainty measured? | [Training](../services/ml/train_robust.py), [calibration profile](../services/ml/models/robust_efficientnet_b4_dr.calibration.json) | [Held-out results and exclusions](calibration.md), [calibration tests](../tests/calibration_test.py) |

## Suggested two-minute recording

| Time | Show on screen | Suggested narration |
| --- | --- | --- |
| 0–12 s | Worker intake and doctor queue side by side | “A screening visit creates two jobs. The worker needs a usable photograph, and someone needs to take responsibility for reviewing it.” |
| 12–32 s | Enter synthetic details, confirm consent and a village. Try the [negative fixture](../tests/fixtures/non-fundus.png), then replace it with the [integration fixture](audit-assets/non_referable-original.png) in single-eye mode. | “A rejected upload gives the worker a chance to retake the image while the patient is still here.” |
| 32–52 s | Submit, show the case ID, score, overlay and routing reason. | “The model proposes a grade. The overlay shows regions influencing that prediction. We use the confirmed location and pending queues to select a doctor.” |
| 52–78 s | Open the assigned doctor's account. Show the original image and pending status, then record an independent demonstration review. | “The specialist can disagree with the model. Until review, the report link withholds the image and clinical details.” |
| 78–98 s | Show the reviewed PDF. Switch to a prepared, consented demo patient account for the app view. Label any separate example. | “The reviewed result can travel back to the patient. The app also supports follow-up after the visit.” |
| 98–120 s | Show the [calibration table](calibration.md) and the latest test summary. | “On 101 held-out photographs the model matched 41 grades. Calibration lowered confidence error from 36.52 to 18.47 percent. It did not correct a single grade. This prototype requires specialist review.” |

The location lookup needs connectivity. For an offline walkthrough after dependency installation, use the [verification runner](../scripts/verify.py). Its integration tests sign a fixed test location and use the real local model and database. The bilateral tests use deterministic substitutes for inference. A simulated queue cannot establish patient impact.

## Mentor checkpoints

- **Morning** — Run one case and one rejected capture. Record the mentor's exact concern, the observed failure and the expected behavior.
- **Evening** — Replay the same case, show the change and link its regression test. Distinguish what was completed during the event from earlier work.
- **Final submission** — Identify the tested commit, include the run summary, and match the narration and deck to that revision. Use the event's actual duration and format rules. Add captions and a text transcript based on the final cut.

## R1 Verification & MC-2 Demo Flow

- **Live quality feedback:** On-device focus, brightness/glare, and visible retinal-field checks run in real time via [LiveRetinaCamera.tsx](../src/components/LiveRetinaCamera.tsx) + [capture-quality.ts](../src/capture-quality.ts) and again on submit via [image_qc.py](../services/backend/image_qc.py).
- **Offline queue & PWA:** Installable [manifest.webmanifest](../public/manifest.webmanifest) + Service Worker [capture-worker.js](../public/capture-worker.js) + IndexedDB queue (`netra-offline-capture`) in [offline-capture.ts](../src/offline-capture.ts) with idempotent `submission_id` retry.
- **Pseudonymous patient ID:** Offline-safe Crockford Base32 generator (`NS-XXXX-XXXX`) in [pseudoId.ts](../src/utils/pseudoId.ts), attached alongside `patient_age` and `diabetes_duration`. GridFS stores images by `case_id` only ([storage.py](../services/backend/storage.py)). Note: `patient_name` and `patient_mobile` remain on `cases` and queued `form` payloads for referral contact; full encrypted separation belongs to R4.
- **20-image before/after retake benchmark:** [R1_RETAKE_EVALUATION.md](R1_RETAKE_EVALUATION.md) (generated by [evaluate_r1_retake.py](../scripts/evaluate_r1_retake.py), chart at [r1_retake_comparison.png](r1_retake_comparison.png)). Controlled synthetic-degradation benchmark — replace with 20 anonymized PHC captures for field validation.

### MC-2 Demo Steps
1. Open `/health-worker` while online and click **Enable offline capture → Download offline files**.
2. Switch browser DevTools Network to **Offline** (or airplane mode).
3. Click **Generate ID**, enter `age` and `diabetes duration`, and test **Open live camera** (or upload `tests/fixtures/non-fundus.png` / a dark image) to show retake guidance.
4. Replace with `docs/audit-assets/non_referable-original.png` so on-device checks pass, confirm labels/consent, and click **Save for sync**.
5. Reload `/health-worker` offline to verify the queued capture persists (`Pending sync`).
6. Switch back online, sync, verify server OpenCV QC pass and case creation, then present [R1_RETAKE_EVALUATION.md](R1_RETAKE_EVALUATION.md).

## Evidence boundaries

Report the dataset, sample size and metric beside each number. The IDRiD result measures exact five-class agreement after exclusions. Patient-level separation remains unverified. Grad-CAM does not identify lesions. No clinical certification, time savings or improvement in health outcomes has been demonstrated. A useful next evaluation would measure retake rate, time to specialist review and completed referrals on a prospective site cohort with appropriate oversight.

Before upload, hide account secrets, invitation links, QR codes and identifying data. Check the archive from a clean checkout. Presentation and video formats are ignored by Git, so attach the event-specific deck and final video separately. Confirm links open without team credentials.
