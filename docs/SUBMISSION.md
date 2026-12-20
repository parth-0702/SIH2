# Netra-Screen | Submission guide

**Can a health worker get a usable retinal image to an available specialist and return a reviewed result to the patient?** Follow one demonstration case across roles. Track the same case ID throughout. Use synthetic patient details and a permitted retinal example.

[Phase 2 requirement-by-requirement audit](PHASE2_REQUIREMENTS.md) · [Local setup and accounts](../README.md#quick-start) · [Verification commands](QUALITY_GATES.md) · [Patient app setup](../patient_app/README.md) · [Model results](calibration.md)

## Local Phase 2 verification

Use the [current test results and requirement map](../EVIDENCE.md) alongside the [CI workflow](../.github/workflows/verify.yml). The [earlier rehearsal](DEMO_REHEARSAL.md) includes setup instructions and synthetic cases.

## What to inspect

| Question | Implementation | Reproducible evidence |
| --- | --- | --- |
| What happens with poor capture or a repeated eye? | [Image checks](../services/backend/image_qc.py) and [duplicate detection](../services/backend/duplicate_eye.py) | [Blur and non-retinal inputs](../tests/image_qc_test.py), [mirrored pair and per-eye review](../tests/bilateral_test.py) |
| Is inference real? | [FastAPI inference](../services/ml/app.py), [backend validation](../services/backend/model_service.py) | [CPU checkpoint regression](../tests/ml_contract.py), [unavailable service and malformed output](../tests/model_service_test.py) |
| What if the nearest doctor is busy? | [Distance and queue policy](../services/backend/routing.py), [transfers](../services/backend/transfers.py) | [Location cases](../tests/routing_patient_location_test.py), [transfer races and timeouts](../tests/transfer_case_test.py) |
| Who can see the result? | [Doctor workspace](../src/pages/Doctor.tsx), [report endpoint](../services/backend/app.py) | [Pending report restrictions](../tests/public_report_pending_test.py), [real GridFS, cross-doctor denial and reviewed PDF](../tests/mongo_integration_test.py) |
| What continues after review? | [Patient API](../services/backend/patient_api.py), [Flutter client](../patient_app/lib/main.dart) | [Consent and handoff](../tests/patient_handoff_test.py), [mobile recovery](../patient_app/test/reliability_test.dart) |
| How is uncertainty measured? | [Training](../services/ml/train_robust.py), [calibration profile](../services/ml/models/robust_efficientnet_b4_dr.calibration.json) | [Held-out results and exclusions](calibration.md), [calibration tests](../tests/calibration_test.py) |

## Recording outline

Plan for five minutes within the 4–6 minute limit. Use separate worker, doctor and administrator browser profiles. Select the location while connected and open the assigned doctor's queue before the upload. Use the same synthetic case ID throughout.

| Planned time | Show on screen | Requirements |
| --- | --- | --- |
| 00:00–00:35 | Replay the five-step guide, switch languages and show the 360 px form and recorded accessibility result. | R5.1, R5.3, R5.4 |
| 00:35–01:35 | Generate an ID, enter age and diabetes duration, select a dark image and play the warning. Replace it, save offline, reload and reconnect. Show the [controlled retake chart](r1_retake_comparison.png). | R1.1–1.4, R5.2 |
| 01:35–02:15 | Show [APTOS grading results](MC2_EVALUATION_REPORT.md), the separate [IDRiD calibration chart](IDRiD-reliability.png), uncertainty flag and Grad-CAM for each eye. | R2.1–2.4 |
| 02:15–03:15 | Match the pending case in the priority queue. Change a grade, add notes, save the referral and open the slip. Show the follow-up date and reminder schedule. | R3.1–3.4 |
| 03:15–04:05 | Find the override in the audit log. Show the role and rate-limit tests, pending and reviewed report controls, and the [identity storage layout](PATIENT_DATA_STORAGE.md). Keep access tokens off screen. | R4.1–4.4 |
| 04:05–05:00 | Show initialization and prediction timing separately, the emulator configuration, latest suite status, coverage, six live integration results and the startup command. | NFR.1–1.4 |

The location lookup needs connectivity. For an offline walkthrough after dependency installation, use the [verification runner](../scripts/verify.py). Its integration tests sign a fixed test location and use the real local model and database. The bilateral tests use deterministic substitutes for inference. A simulated queue cannot establish patient impact.

## Mentor checkpoints

- **Morning** — Run one case and one rejected capture. Record the mentor's exact concern, the observed failure and the expected behavior.
- **Evening** — Replay the same case, show the change and link its regression test. Distinguish what was completed during the event from earlier work.
- **Final submission** — Identify the tested commit, include the run summary, and match the narration and deck to that revision. Match the timestamps and screenshots in [EVIDENCE.md](../EVIDENCE.md) to the final cut.

## R1 Verification & MC-2 Demo Flow

- [On-device quality checks](../src/capture-quality.ts) run after taking or selecting a photo. [Server checks](../services/backend/image_qc.py) repeat on submission.
- **Offline queue & PWA:** Installable [manifest.webmanifest](../public/manifest.webmanifest) + Service Worker [capture-worker.js](../public/capture-worker.js) + IndexedDB queue (`netra-offline-capture`) in [offline-capture.ts](../src/offline-capture.ts) with idempotent `submission_id` retry.
- **Pseudonymous patient ID:** The [offline-safe generator](../src/utils/pseudoId.ts) attaches an ID alongside age and diabetes duration. GridFS stores images under case IDs. [Patient identity storage](PATIENT_DATA_STORAGE.md) documents the separate encrypted records and queue protection.
- **20-image before/after retake benchmark:** [R1_RETAKE_EVALUATION.md](R1_RETAKE_EVALUATION.md) (generated by [evaluate_r1_retake.py](../scripts/evaluate_r1_retake.py), chart at [r1_retake_comparison.png](r1_retake_comparison.png)). Controlled synthetic-degradation benchmark — replace with 20 anonymized PHC captures for field validation.

### MC-2 Demo Steps
1. Open `/health-worker` while online and click **Enable offline capture → Download offline files**.
2. Switch browser DevTools Network to **Offline** (or airplane mode).
3. Click **Generate ID**, enter `age` and `diabetes duration`, and select a dark photo to show retake guidance.
4. Replace with `docs/audit-assets/non_referable-original.png` so on-device checks pass, confirm labels/consent, and click **Save for sync**.
5. Reload `/health-worker` offline to verify the queued capture persists (`Pending sync`).
6. Switch back online, sync, verify server OpenCV QC pass and case creation, then present [R1_RETAKE_EVALUATION.md](R1_RETAKE_EVALUATION.md).

## Evidence boundaries

Report the dataset, sample size and metric beside each number. The IDRiD result measures exact five-class agreement after exclusions. Patient-level separation remains unverified. Grad-CAM does not identify lesions. No clinical certification, time savings or improvement in health outcomes has been demonstrated. A useful next evaluation would measure retake rate, time to specialist review and completed referrals on a prospective site cohort with appropriate oversight.

Before upload, hide account secrets, invitation links, QR codes and identifying data. Check the archive from a clean checkout. Presentation and video formats are ignored by Git, so attach the event-specific deck and final video separately. Confirm links open without team credentials.
