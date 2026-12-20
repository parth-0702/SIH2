# Netra Screen · HWA26-4KQ6

[Run the demo](README.md#windows-team-demo) · [Architecture](README.md#architecture) · [Run the checks](docs/QUALITY_GATES.md) · [Detailed findings](docs/PHASE2_REQUIREMENTS.md)

## Local verification

20 December 2026 · Windows working tree based on `07346fe` · Disposable MongoDB, GridFS and CPU inference.

| Check | Result |
| --- | --- |
| `npm run build` and `npm test` | Build passed. All 58 web tests passed. |
| `flutter test --no-pub` in [patient_app](patient_app/README.md) | All 54 tests in the 11 tracked test files passed. |
| `python tests/ml_contract.py` | The bundled CPU model passed health, input rejection, checkpoint identity, class mapping and Grad-CAM checks. |
| `node tests/offline-capture-browser.cjs` | Edge passed the 360 px capture, onboarding, multilingual playback, encrypted queue migration and retry checks with a simulated API. |
| `node tests/report-browser.cjs` | Edge opened a reviewed report by link, loaded both images, downloaded the PDF and reloaded the page with a simulated API. |
| `python scripts/verify.py --coverage` with a local `--mongod` path | 265 of 266 passed, including all six live integrations. Zero skips. Branch-aware backend coverage reached 74.10% against the 60% target. |

The Python suite exits with one failure. In [the avoided-food test](tests/clinical_rag_test.py), the [local draft template](services/backend/care_rag.py) suggests leafy vegetables even when the patient lists them under avoided foods.

## Requirement map

Times refer to the [planned five-minute demonstration](docs/SUBMISSION.md#recording-outline). The last column identifies the screen or recorded evidence to inspect. The [19 December snapshot](docs/verification-snapshot.json) supplies historical measurements for CPU timing, accessibility and Android.

| Check | Implementation | Test or measurement | Planned time and evidence |
| --- | --- | --- | --- |
| R1.1 Photo quality | [Capture metrics](src/capture-quality.ts) | [Browser capture](tests/offline-capture-browser.cjs) | 00:50 · Warnings after photo selection. Continuous viewfinder feedback is unavailable. |
| R1.2 Offline upload | [IndexedDB queue](src/offline-capture.ts) | [Offline reload and retry](tests/offline-capture-browser.cjs) | 01:00 · Pending capture survives reload and syncs on reconnect. |
| R1.3 Intake | [Worker form](src/pages/HealthWorker.tsx) | [ID generator](tests/pseudo-id.test.mjs) and [submitted fields](tests/offline-capture-browser.cjs) | 00:35 · Generated ID, age and diabetes duration. |
| R1.4 Retakes | [Evaluation script](scripts/evaluate_r1_retake.py) | [Controlled pairs](docs/R1_RETAKE_EVALUATION.md) | 01:20 · [Chart](docs/r1_retake_comparison.png) shows 16/20 rejected before and 0/20 after. Four originals were reused. |
| R2.1 Grading | [Inference](services/ml/inference.py) | [Saved checkpoint metrics](services/ml/models/robust_efficientnet_b4_dr.meta.json) | 01:35 · APTOS held-out set, 701 images, QWK 0.9109. |
| R2.2 Calibration | [Temperature scaling](services/ml/calibration.py) | [Calibration tests](tests/calibration_test.py) | 01:45 · [IDRiD diagram](docs/IDRiD-reliability.png), 101 images, ECE 36.52% to 18.47%. |
| R2.3 Uncertainty | [API triage](services/backend/app.py) | [Uncertain eye retained](tests/bilateral_test.py) | 01:55 · Priority flag on the submitted case. |
| R2.4 Grad-CAM | [Overlay generation](services/ml/gradcam.py) | [Model contract](tests/ml_contract.py) | 02:05 · Compare the [original](docs/audit-assets/uncertain-original.png) and [overlay](docs/audit-assets/uncertain-overlay.png). |
| R3.1 Queue priority | [Case ordering](src/case-filters.ts) | [Sort tests](tests/case-filters.test.mjs) and [timed refresh](tests/walkthrough-browser.cjs) | 02:15 · Match the case ID in the assigned doctor's queue. |
| R3.2 Review | [Doctor review](services/backend/app.py) | [Grade override event](tests/mongo_integration_test.py) | 02:25 · Model grade, doctor grade and saved note. |
| R3.3 Referral | [Facility selection](services/backend/routing.py) and [PDF](services/backend/pdf_report.py) | [Directory checks](tests/r3_r4_gaps_test.py) | 02:45 · Nearest active listed facility on the slip. |
| R3.4 Follow-up | [Reminder scheduling](patient_app/lib/config_reminders.dart) | [Grade rules](tests/r3_r4_gaps_test.py) and [Android probe](patient_app/tool/verify_reminders.dart) | 03:00 · Follow-up and reminder dates. Scheduling checked on an emulator. |
| R4.1 Role restrictions | [Role guards](services/backend/auth.py) | [Role matrix](tests/mongo_integration_test.py) | 03:15 · Administrator audit event and wrong-role 403. |
| R4.2 Request handling | [Validation](services/backend/request_validation.py) and [rate limits](services/backend/rate_limit.py) | [Route checks](tests/r3_r4_gaps_test.py) | 03:25 · Invalid requests and 429 with Retry-After. |
| R4.3 Credentials and links | [Seeding](services/backend/seed.py) and [report API](services/backend/app.py) | [Report access](tests/public_report_pending_test.py) | 03:35 · Pending links show status. A complete reviewed link grants access without login. |
| R4.4 Patient identity | [Separate records](services/backend/private_records.py) | [Identity tests](tests/patient_identity_test.py) | 03:50 · [Storage layout](docs/PATIENT_DATA_STORAGE.md) and pseudonymous image IDs. |
| R5.1 Languages | [Translation catalog](src/i18n/translations.ts) | [Locale switching](tests/offline-capture-browser.cjs) | 00:15 · English, Telugu and Hindi intake. |
| R5.2 Read aloud | [Listen control](src/components/ListenToAlert.tsx) | [Playback checks](tests/offline-capture-browser.cjs) | 00:50 · Play a photo warning in the selected language. |
| R5.3 Small screens | [Capture styles](src/r5-accessibility.css) | [360 px and accessibility checks](docs/QUALITY_GATES.md) | 00:25 · Form width and recorded accessibility results. |
| R5.4 Onboarding | [Capture guide](src/components/CaptureOnboarding.tsx) | [Guide replay](tests/offline-capture-browser.cjs) | 00:00 · Complete the five steps and reopen the guide. |
| NFR.1 Performance | [Prediction endpoint](services/ml/app.py) | [CPU benchmark](scripts/benchmark_cpu.py) and [Android check](docs/QUALITY_GATES.md#android-verification) | 04:05 · Separate startup and prediction times. The 2 GB test used an emulator. |
| NFR.2 Coverage | [Verification runner](scripts/verify.py) | [CI threshold](.github/workflows/verify.yml) | 04:20 · Show the suite result and branch-aware coverage together. |
| NFR.3 Integration | [API](services/backend/app.py) | [Live workflow](tests/mongo_integration_test.py) | 04:35 · Six integration results including submission, review and referral. |
| NFR.4 Setup | [Launcher](Team-Demo.cmd) | [First launch](docs/QUALITY_GATES.md#first-launch) | 04:45 · Prerequisites, startup command and service health checks. |
