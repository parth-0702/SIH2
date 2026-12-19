# Netra-Screen Phase 2 verification

Team #Arjuna · HWA26-4KQ6 · 42 rubric points across R1–R5 and NFR. The table follows every “Done when” check in the organizer’s four-page requirements PDF. **Verified** means a local check ran or versioned evidence supports the claim. **Partial** means a working implementation or scoped result exists with a material limitation. **Open** means the requested evidence or feature is missing.

[Verification snapshot](verification-snapshot.json) · [Reproduction commands](QUALITY_GATES.md) · [Recording outline](SUBMISSION.md#three-minute-recording-outline)

## R1 · Capture and offline queue · 10 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R1.1 Live blur, brightness and field-of-view feedback | Verified | [Live viewfinder](../src/components/LiveRetinaCamera.tsx) updates before capture using [local image metrics](../src/capture-quality.ts). The API independently applies [OpenCV QC](../services/backend/image_qc.py). The browser check opens the fake camera offline, observes live measurements and verifies that Escape stops its video track. Physical fundus-camera integration remains untested here. |
| R1.2 Offline queue and upload when connected | Verified | [IndexedDB queue and sync](../src/offline-capture.ts) and the [service worker](../public/capture-worker.js). The [browser test](../tests/offline-capture-browser.cjs) captures offline, reloads the page, reconnects, retries a 503 and reuses the submission ID. Upload is intercepted by a test API. |
| R1.3 Pseudonymous ID, age and diabetes duration | Verified | The [intake](../src/pages/HealthWorker.tsx) collects all three. The browser test asserts the three values reach the multipart upload. The [API](../services/backend/app.py) validates them while accepting older clients. |
| R1.4 Before/after count on 20 images | Partial | The [versioned report](R1_RETAKE_EVALUATION.md) measures 16 rejected before and 0 after over 20 controlled pairs. Four originals were reused to model common errors. The test measures synthetic degradation and replacement, with no observed retakes by health workers at a PHC. |

## R2 · Validated grading and calibrated confidence · 9 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R2.1 Public set with QWK ≥ 0.80 or referable-DR sensitivity ≥ 90% | Verified from versioned evidence | Bundled checkpoint metadata reports APTOS 2019 held-out test data, **n = 701**, **QWK 0.9109** and **94.53% sensitivity** at P(grade 2–4) ≥ 0.50. This audit checked the saved evidence and used the same checkpoint in the live suite. The public APTOS cohort was unavailable locally for a fresh evaluation. The separate IDRiD cohort had **40.59% exact-grade accuracy**. [Checkpoint metadata](../services/ml/models/robust_efficientnet_b4_dr.meta.json) · [Evaluation report](MC2_EVALUATION_REPORT.md) |
| R2.2 Temperature scaling and reliability diagram | Verified | The profile is bound to the checkpoint digest. On **101 IDRiD test images**, ECE fell from **36.52% to 18.47%**. [Calibration method](calibration.md) · [Reliability diagram](IDRiD-reliability.png) · [Scoring tests](../tests/calibration_test.py) |
| R2.3 Uncertain cases automatically routed to review | Verified | The backend prioritizes low-confidence and ambiguous scans for the assigned doctor. The [bilateral test](../tests/bilateral_test.py) checks case retention and the uncertainty event. The [MC-2 report](MC2_EVALUATION_REPORT.md) records an uncertain IDRiD example. |
| R2.4 Grad-CAM for each graded image | Verified | The [inference endpoint](../services/ml/app.py) requires a visible overlay before returning a grade. [ML contract](../tests/ml_contract.py) verifies real inference and overlay output. [Per-eye integration tests](../tests/bilateral_test.py) and [case detail](../src/components/CaseResultCard.tsx) cover eye selection. |

## R3 · Review, referral and follow-up · 7 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R3.1 Urgent pending cases first and visible within a minute | Partial | The [doctor page](../src/pages/Doctor.tsx) refreshes every **15 seconds** and the [queue sort](../src/case-filters.ts) prioritizes urgent pending cases. The API publishes the case when upload and inference succeed. The live integration suite verifies visibility in the assigned queue. A timed upload-to-visible test on the deployed stack remains open. |
| R3.2 Confirm or override grade with notes and audit | Verified | The [review endpoint](../services/backend/app.py) keeps the model grade alongside the doctor's grade, saves review notes, and records changed grades in a `grade_override` event. The [live integration test](../tests/mongo_integration_test.py) verifies the reviewed grade and audit event. |
| R3.3 Nearest eye hospital and printable slip | Partial | A doctor’s referral records the closest facility in the [registered doctor directory](../services/backend/routing.py) by straight-line distance and exposes a [printable slip](../services/backend/pdf_report.py) to assigned staff. Real MongoDB integration verifies selection and PDF download. Coverage and availability of hospitals beyond the demo directory remain unverified. |
| R3.4 Grade-based automatic follow-up reminders | Partial | [Review finalization](../services/backend/follow_up.py) derives the date from the approved grade template and preserves a clinician-entered date. The [Flutter scheduler](../patient_app/lib/config_reminders.dart) schedules local reminders when the patient has a linked plan and enabled reminders with lead days. The integration uses a synthetic interval. The seed ships without clinical intervals, and physical-device reminder delivery remains unverified. |

## R4 · Access control and patient data · 7 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R4.1 Health worker, doctor and admin with 403 for wrong role | Verified for covered actions | [Role guards](../services/backend/auth.py) use the stored role. The [admin workspace](../src/pages/AdminAudit.tsx) sees only case-event metadata. The [live integration test](../tests/mongo_integration_test.py) logs in with all three roles and checks denials. Some ownership denials use 404 to conceal case existence. |
| R4.2 Validation, rate limits and safe errors | Partial | [Shared MongoDB rate counters](../services/backend/rate_limit.py) protect staff login and selected high-cost actions. Integration verifies 429 and `Retry-After`. Existing image, input, and model-failure tests cover the main screening path. A complete validation and rate-limit inventory across every API remains open. |
| R4.3 Hash passwords, keep secrets external and limit data exposure | Partial | Staff passwords use bcrypt. Runtime integrations take credentials from environment settings. The admin feed omits private notes and the review audit no longer copies clinical free text. Staff responses still include data needed for assigned work, and reviewed report links provide bearer access. Demo credentials are versioned for isolated test instances. An exhaustive API/log disclosure review remains open. |
| R4.4 Pseudonymous images and separately encrypted personal details | Verified locally | GridFS stores images under random case IDs. Personal details are stored as authenticated ciphertext in a separate case-identity collection. The offline queue encrypts identifying form fields and filenames, and notification and account copies are encrypted. The migration restores authorized access to older records. [Implementation, migration and tests](PATIENT_DATA_STORAGE.md) |

## R5 · Telugu, Hindi and accessible capture · 5 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R5.1 English, Telugu and Hindi across capture screens | Partial | The [language switcher](../src/components/AccessibilityBar.tsx) and [locale catalog](../src/i18n/translations.ts) cover primary intake, queue, capture feedback and onboarding. Some server-returned errors and secondary clinical detail still contain English. |
| R5.2 Key result or alert read aloud in selected language | Partial | [Speech controls](../src/components/ListenToAlert.tsx) read photo warnings and pending triage in the selected locale. Browser automation asserts Telugu/Hindi utterance text and locale. Audible playback depends on an installed voice and still needs an on-device check. |
| R5.3 360 px without horizontal scroll and accessibility scan | Verified for the tested capture form | The [browser test](../tests/offline-capture-browser.cjs) exercised the form at 360 px and checked width in Telugu and Hindi. Lighthouse scored the capture screen **100/100**, and the separate axe scan reported zero violations. |
| R5.4 First-run onboarding of at most five steps, replayable | Verified | [Capture guide](../src/components/CaptureOnboarding.tsx) has five steps. The browser test completes it, reopens it at step 1 and dismisses it. |

## NFR · Performance, tests and setup · 4 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| NFR.1 CPU under 3 seconds and capture works on a 2 GB phone | Partial | [CPU grading benchmark](../scripts/benchmark_cpu.py) exercised four fixtures three times each with real QC, grading and Grad-CAM. Warmed median **0.71 s**, worst **1.11 s**. First request **7.13 s** including model load. The 360 px desktop browser test does not establish behavior on a 2 GB phone. |
| NFR.2 One-command suite and at least 60% backend coverage | Verified | `python scripts/verify.py --coverage` produced **72.89%** branch-aware backend coverage, with **244 tests**, **six real integrations**, **zero skips**, and no failures. The [CI workflow](../.github/workflows/verify.yml) enforces the threshold and uploads both reports. |
| NFR.3 Integration test of the main user flow | Verified | [Real MongoDB, GridFS and CPU inference](../tests/mongo_integration_test.py) covers login, capture, case visibility, doctor decision, saved follow-up, report and referral slip. The live test uses a synthetic patient and a de-identified retinal fixture. |
| NFR.4 One-command setup and README | Partial | [Windows starter](../Team-Demo.cmd) installs app dependencies, seeds the database and starts three services when MongoDB, Node.js and uv are present. [README](../README.md) documents setup, configuration, test commands and architecture. This audit did not run first-time setup on a clean machine. |

## Submission evidence

| Organizer deliverable | Audit result |
| --- | --- |
| Working demo covering R1–R5 and NFR | [Demo walkthrough](SUBMISSION.md) and the checks above. Partial items remain available to the evaluator as explicit gaps. |
| GitHub repository tagged `phase2-final` with history | Local history exists. The tag was absent locally during this audit. Remote tag and per-member Mentor Connect commit compliance remain unverified. |
| README and one-page architecture diagram | Included in the [README](../README.md#architecture). |
| Test evidence and three-minute video | [Commands and output locations](QUALITY_GATES.md) and a [three-minute recording outline](SUBMISSION.md#three-minute-recording-outline). The locally inspected product and explainer clips were about 57 s and 107 s respectively. A three-minute Phase 2 cut remains unverified. |
