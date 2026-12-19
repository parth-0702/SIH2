# Netra-Screen | Submission guide

**Can a health worker get a usable retinal image to an available specialist and return a reviewed result to the patient?** Follow one demonstration case across roles. Track the same case ID throughout. Use synthetic patient details and a permitted retinal example.

[Phase 2 requirement-by-requirement audit](PHASE2_REQUIREMENTS.md) · [Local setup and accounts](../README.md#quick-start) · [Verification commands](QUALITY_GATES.md) · [Patient app setup](../patient_app/README.md) · [Model results](calibration.md)

## Local Phase 2 verification

See the [latest rehearsal](DEMO_REHEARSAL.md) for current measurements, the role-by-role sequence and the three partial requirements. The figures below and the sample narration refer to the earlier [verification snapshot](verification-snapshot.json).

[Current checklist and measurements](PHASE2_REQUIREMENTS.md) · [Automated checks](../.github/workflows/verify.yml)

The latest local Phase 2 run passed 57 web tests, 52 Flutter tests and 259 Python tests, including six live integration checks with zero skips. Branch-aware backend coverage was 74.26%. Use the latest CI run for the submitted revision.

## What to inspect

| Question | Implementation | Reproducible evidence |
| --- | --- | --- |
| What happens with poor capture or a repeated eye? | [Image checks](../services/backend/image_qc.py) and [duplicate detection](../services/backend/duplicate_eye.py) | [Blur and non-retinal inputs](../tests/image_qc_test.py), [mirrored pair and per-eye review](../tests/bilateral_test.py) |
| Is inference real? | [FastAPI inference](../services/ml/app.py), [backend validation](../services/backend/model_service.py) | [CPU checkpoint regression](../tests/ml_contract.py), [unavailable service and malformed output](../tests/model_service_test.py) |
| What if the nearest doctor is busy? | [Distance and queue policy](../services/backend/routing.py), [transfers](../services/backend/transfers.py) | [Location cases](../tests/routing_patient_location_test.py), [transfer races and timeouts](../tests/transfer_case_test.py) |
| Who can see the result? | [Doctor workspace](../src/pages/Doctor.tsx), [report endpoint](../services/backend/app.py) | [Pending report restrictions](../tests/public_report_pending_test.py), [real GridFS, cross-doctor denial and reviewed PDF](../tests/mongo_integration_test.py) |
| What continues after review? | [Patient API](../services/backend/patient_api.py), [Flutter client](../patient_app/lib/main.dart) | [Consent and handoff](../tests/patient_handoff_test.py), [mobile recovery](../patient_app/test/reliability_test.dart) |
| How is uncertainty measured? | [Training](../services/ml/train_robust.py), [calibration profile](../services/ml/models/robust_efficientnet_b4_dr.calibration.json) | [Held-out results and exclusions](calibration.md), [calibration tests](../tests/calibration_test.py) |

## Three-minute recording outline

| Time | Show on screen | Suggested narration |
| --- | --- | --- |
| 0 to 25 s | Replay the capture guide at 360 px, switch to Telugu and select a photo. | The app checks blur, lighting and the visible retinal field as soon as we select a photo. |
| 25–55 s | Use synthetic intake details, reject a dark image, tap Listen, replace the image, save offline, reload and reconnect. Show the [20-pair comparison](R1_RETAKE_EVALUATION.md). | “The capture survives an offline reload. In our controlled image test, 16 first attempts failed quality checks and all 20 replacement images passed.” |
| 55–85 s | Show the result, per-eye Grad-CAM, uncertainty priority, reliability diagram and [APTOS results](MC2_EVALUATION_REPORT.md). | “The held-out APTOS test reached 0.9109 kappa. On a separate IDRiD test, temperature scaling reduced confidence error from 36.52 to 18.47 percent. A doctor reviews the case.” |
| 85–125 s | Open the assigned doctor’s queue, override one grade, record notes, create the referral and open the slip. Show the grade-based follow-up date and the scheduled reminder dates. | “The override is recorded. The slip names the nearest eye hospital in our directory, and the configured grade template supplies a follow-up date.” |
| 125–150 s | Sign in as the admin and show the review audit event. Show a wrong-role 403 and the login integration’s 429 assertion. | “The audit view shows the action, case, actor and timestamp. It does not expose the clinical notes.” |
| 150–180 s | Show the start command, browser accessibility report, coverage summary and CPU benchmark with initialization and grading times shown separately. | “All 259 Python tests passed, including six live integrations. On this computer, model startup took 3.082 seconds. The first grading request took 0.664 seconds and the slowest subsequent request took 0.920 seconds.” |

The location lookup needs connectivity. For an offline walkthrough after dependency installation, use the [verification runner](../scripts/verify.py). Its integration tests sign a fixed test location and use the real local model and database. The bilateral tests use deterministic substitutes for inference. A simulated queue cannot establish patient impact.

## Mentor checkpoints

- **Morning** — Run one case and one rejected capture. Record the mentor's exact concern, the observed failure and the expected behavior.
- **Evening** — Replay the same case, show the change and link its regression test. Distinguish what was completed during the event from earlier work.
- **Final submission** — Identify the tested commit, include the run summary, and match the narration and deck to that revision. Use the event's actual duration and format rules. Add captions and a text transcript based on the final cut.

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
