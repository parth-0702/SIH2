# Netra-Screen Phase 2 verification

HWA26-4KQ6 · 42 rubric points across R1–R5 and NFR. The table follows every “Done when” check in the organizer’s four-page requirements PDF. **Verified** means a local check ran or versioned evidence supports the claim. **Partial** means a working implementation or scoped result exists with a material limitation. **Open** means the requested evidence or feature is missing.

The [current evidence index](../EVIDENCE.md) maps all 24 checks to code and tests. R1.1 covers post-capture feedback, R1.4 uses controlled images and NFR.1 uses an emulator. NFR.2 meets the coverage threshold with one failing test. The [19 December rehearsal](DEMO_REHEARSAL.md) records earlier results.

[Verification snapshot](verification-snapshot.json) · [Reproduction commands](QUALITY_GATES.md) · [Recording outline](SUBMISSION.md#recording-outline)

## R1 · Capture and offline queue · 10 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R1.1 Live blur, brightness and field-of-view feedback | Partial | [New Screening](../src/components/EyeCapture.tsx) checks [image quality](../src/capture-quality.ts) immediately after taking or selecting a photo. [OpenCV](../services/backend/image_qc.py) checks again on submission. The live viewfinder is no longer available. |
| R1.2 Offline queue and upload when connected | Verified | [IndexedDB queue and sync](../src/offline-capture.ts) and the [service worker](../public/capture-worker.js). The [browser test](../tests/offline-capture-browser.cjs) captures offline, reloads the page, reconnects, retries a 503 and reuses the submission ID. Upload is intercepted by a test API. |
| R1.3 Pseudonymous ID, age and diabetes duration | Verified | The [intake](../src/pages/HealthWorker.tsx) collects all three. The browser test asserts the three values reach the multipart upload. The [API](../services/backend/app.py) validates them while accepting older clients. |
| R1.4 Before/after count on 20 images | Partial | The [versioned report](R1_RETAKE_EVALUATION.md) measures 16 rejected before and 0 after over 20 controlled pairs. Four originals were reused to model common errors. A second [controlled assessment](DEMO_REHEARSAL.md#additional-evidence) used 20 distinct IDRiD originals and measured 20 rejected degraded copies and 2 rejected originals. The test measures synthetic degradation and replacement, with no observed retakes by health workers at a PHC. |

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
| R3.1 Urgent pending cases first and visible within a minute | Verified locally | The [priority sort](../src/case-filters.ts) puts pending cases first, then prioritizes urgency. The [Chrome test](../tests/walkthrough-browser.cjs) uploaded an uncertain retinal fixture through the worker API. The assigned doctor saw the row after **15.15 s** without refreshing manually. This includes CPU grading, MongoDB and the normal 15 s poll. Hosted latency remains unmeasured. |
| R3.2 Confirm or override grade with notes and audit | Verified | The [review endpoint](../services/backend/app.py) keeps the model grade alongside the doctor's grade, saves review notes, and records changed grades in a `grade_override` event. The [live integration test](../tests/mongo_integration_test.py) verifies the reviewed grade and audit event. |
| R3.3 Nearest eye hospital and printable slip | Verified for listed hospitals | The [routing function](../services/backend/routing.py) finds the nearest active site by straight-line distance from the patient, independent of doctor workload. The [ten-site directory](../services/backend/seed/eye_hospitals.json) records OpenStreetMap references, including [Hyderabad](https://mapcarta.com/N6546607643) and [Kakinada](https://mapcarta.com/N6758738398). [MongoDB integration](../tests/mongo_integration_test.py) checks a referral to Sarojini Devi Eye Hospital about 4.8 km away and a downloadable [PDF slip](../services/backend/pdf_report.py). [Additional tests](../tests/r3_r4_gaps_test.py) cover another city, missing coordinates and closed sites. Admins can exclude and restore sites for future referrals. The directory has no live capacity feed. |
| R3.4 Grade-based automatic follow-up reminders | Verified on emulator | [Grade tests](../tests/r3_r4_gaps_test.py) cover all five grades and protect reviewed templates while withdrawing legacy seed approvals. The [saved plan](../src/components/SavedCarePlan.tsx) displays reminder dates. The patient app schedules future alerts on first sync and respects opt-outs. The [Android probe](../patient_app/tool/verify_reminders.dart) queried the OS notification plugin, found IDs 100 and 101 and confirmed cancellation. The emulator posted a test reminder after about 16 seconds. Physical device delivery remains unverified. Intervals are demonstration settings requiring clinical review. |

## R4 · Access control and patient data · 7 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R4.1 Health worker, doctor and admin with 403 for wrong role | Verified for covered actions | [Role guards](../services/backend/auth.py) use the stored role. The [admin workspace](../src/pages/AdminAudit.tsx) limits the case log to metadata. [Operations tests](../tests/config_api_test.py) cover staff sign-out and referral directory controls. The [live integration test](../tests/mongo_integration_test.py) logs in with all three roles and checks denials. Some ownership denials use 404 to conceal case existence. |
| R4.2 Validation, rate limits and safe errors | Verified for tested controls | [Shared validation](../services/backend/request_validation.py) enforces JSON, multipart, path and query bounds. [Route tests](../tests/r3_r4_gaps_test.py) submit malformed requests to every registered Flask API route and check rejection. They cover duplicate fields, numeric bounds, safe responses and 429 with Retry-After on main actions. [Real database tests](../tests/mongo_integration_test.py) verify login throttling. These checks cover specific inputs and workflow rules. They cannot prove every possible error is handled. |
| R4.3 Hash passwords, keep secrets external and limit data exposure | Verified locally | [Seeding](../services/backend/seed.py) uses bcrypt and generates local credentials outside source control. [Login](../src/pages/Login.tsx) obtains demo passwords through a loopback-only [Vite endpoint](../vite.config.ts). All 17 demo selections passed. The build scan found neither the previous password pattern nor the injected test marker. Rotate previously exposed credentials before reusing a hosted demo. [Report tests](../tests/public_report_pending_test.py), [browser checks](../tests/report-browser.cjs) and [logging tests](../tests/r3_r4_gaps_test.py) passed for the covered access and redaction paths. |
| R4.4 Pseudonymous images and separately encrypted personal details | Verified locally | GridFS stores images under random case IDs. Personal details are stored as authenticated ciphertext in a separate case-identity collection. The offline queue encrypts identifying form fields and filenames, and notification and account copies are encrypted. The migration restores authorized access to older records. [Implementation, migration and tests](PATIENT_DATA_STORAGE.md) |

## R5 · Telugu, Hindi and accessible capture · 5 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| R5.1 English, Telugu and Hindi across capture screens | Verified for the capture workflow | The [language switcher](../src/components/AccessibilityBar.tsx) applies the [English, Telugu and Hindi catalog](../src/i18n/translations.ts) to sign-in, intake, photo feedback, queue, review details, profile and errors. [Browser tests](../tests/offline-capture-browser.cjs) switch language with a photo selected and open a flagged result in all three locales. Names, user notes, addresses and provider text retain their original language. |
| R5.2 Key result or alert read aloud in selected language | Verified for playback | [Listen](../src/components/ListenToAlert.tsx) uses a matching device voice or localized [offline speech](../public/alerts). Chrome decoded all 27 files and verified non-silent audio, then advanced playback in English, Telugu and Hindi on both urgent results and photo warnings. Android WebView played warnings in each language. The tests measure playback, without a human pronunciation review. |
| R5.3 360 px without horizontal scroll and accessibility scan | Verified for the tested capture form | The [browser test](../tests/offline-capture-browser.cjs) exercised the form at 360 px and checked width in Telugu and Hindi. Lighthouse scored the capture screen **100/100**, and the separate axe scan reported zero violations. |
| R5.4 First-run onboarding of at most five steps, replayable | Verified | [Capture guide](../src/components/CaptureOnboarding.tsx) has five steps. The browser test completes it, reopens it at step 1 and dismisses it. |

## NFR · Performance, tests and setup · 4 points

| Check | Status | Implementation and evidence |
| --- | --- | --- |
| NFR.1 CPU under 3 seconds and capture works on a 2 GB phone | Partial | [CPU timings](../scripts/benchmark_cpu.py) include decoding, QC, calibrated grading and Grad-CAM. Model initialization took **3.082 s** before service readiness. The first request took **0.664 s**. Twelve subsequent requests had a **0.627 s** median and **0.920 s** maximum. The [2 GB Android test](QUALITY_GATES.md#android-verification) passed intake, rejection, replacement and speech at 360 px in Android 16 WebView with 2,018,820 KiB reported memory. A physical 2 GB handset remains unverified. |
| NFR.2 One-command suite and at least 60% backend coverage | Coverage met, suite failing | The [local run](../EVIDENCE.md#local-verification) measured **74.10%** branch-aware coverage. All six live integrations passed. One of 266 tests failed on the local care-plan draft. The [CI workflow](../.github/workflows/verify.yml) checks the suite and the threshold. |
| NFR.3 Integration test of the main user flow | Verified | [Real MongoDB, GridFS and CPU inference](../tests/mongo_integration_test.py) covers login, capture, case visibility, doctor decision, saved follow-up, report and referral slip. The live test uses a synthetic patient and a de-identified retinal fixture. |
| NFR.4 One-command setup and README | Verified in a fresh project copy | One [Team-Demo.cmd](../Team-Demo.cmd) invocation installed dependencies, seeded a disposable MongoDB and started all three services. The [first launch check](QUALITY_GATES.md#first-launch) got HTTP 200 from the web root, API and model health endpoints and all three staff sign-ins. The [README](../README.md#windows-team-demo) covers prerequisites, environment and tests. The Windows host already had Node, uv, Python, MongoDB binaries and package caches. A new operating system installation was not tested. |

## Walkthrough playback

The [browser test](../tests/walkthrough-browser.cjs) verified preview, pause, seek, speed change, publication and replay. The sampled audio and video clock difference was **14.62 ms** at 1.25×. This single sample measures playback timing. It does not measure lip-reading accuracy. The [frame test](../tests/walkthrough_api_test.py) decoded 50 frames and confirmed movement during a tone and closure during silence. The local effect approximates speech with a manually aligned mouth. Live D-ID rendering and Android video decoding were not exercised. [Walkthrough instructions](../README.md#doctor-photo-walkthrough)

## Submission evidence

Use team code `HWA26-4KQ6` throughout the submission. The deadline is **20 December 2026 at 2:00 PM**.

| Deliverable | Final check |
| --- | --- |
| Public GitHub repository | Tag the submitted revision `phase2-final` and retain the full commit history. |
| `HWA26-4KQ6_code.zip` | Include `.git`. Exclude dependency directories, virtual environments, local environment files and private keys. |
| [README](../README.md) | Check [setup](../README.md#getting-started), environment variables, [tests](../README.md#testing-and-quality-gates) and [architecture](../README.md#architecture). |
| `HWA26-4KQ6_docs.pdf` | Match the screenshots to R1–R5 and NFR using synthetic cases. |
| `screenshots.zip` | Include only PNG, JPG or WebP screenshots in the screenshots folder. Maximum 50 MB. |
| `HWA26-4KQ6_demo.mp4` | Show each requirement in 4–5 minutes, within the portal limit of 300 MB. The [outline](SUBMISSION.md#recording-outline) targets five minutes. |
| [EVIDENCE.md](../EVIDENCE.md) (recommended) | Check each file, test, screenshot and timestamp against the final revision and recording. |

## Event rules

The verification run used disposable accounts, synthetic contact details, a de-identified fixture and local processing. No paid rendering or real patient data was needed for these tests. Dataset permissions, team authorship, member explanations and the final demonstration require separate review. The app presents results as screening support and requires doctor review.
