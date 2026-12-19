# Netra-Screen — Phase 2 Implementation, Logic & Proof Document

> Historical snapshot. Use the [current checklist](PHASE2_REQUIREMENTS.md) and [demo rehearsal](DEMO_REHEARSAL.md) for the presentation. Capture checks now run after photo selection. The live viewfinder described below is no longer available.

**Team:** #Arjuna (`HWA26-4KQ6`)  
**Scope:** Full breakdown of Phase-2 requirements (**R1–R5 + NFR**, 42 rubric points), implementation logic, created/modified files, verification coverage, remaining field/submission tasks, and measured proof.  
**Clinical Governance Notice:** *Research and hackathon prototype. Not a clinically validated medical device (`clinicallyValidated: false`). Doctors make all clinical decisions.*

---

## 1. Executive Summary & Rubric Coverage

| Code | Requirement | Points | Checked In | Status | Proof Document |
|---|---|---:|---|---|---|
| **R1** | Health-worker capture app with quality guidance & offline queue | 10 | MC-2 | `R1.1–R1.3` Verified; `R1.4` Partial (controlled benchmark) | [Netra_Screen_R1_Proof.pdf](Netra_Screen_R1_Proof.pdf) |
| **R2** | Validated DR grading with calibrated confidence & Grad-CAM | 9 | MC-2 | **All 4 checks Verified** | [Netra_Screen_R2_MC2_Proof.pdf](Netra_Screen_R2_MC2_Proof.pdf) |
| **R3** | Doctor review, referral & automatic follow-up workflow | 7 | MC-3 | `R3.2, R3.4` Verified locally; `R3.1, R3.3` Partial | [Netra_Screen_R3_Proof.pdf](Netra_Screen_R3_Proof.pdf) |
| **R4** | Role-based access & protection of retinal images and patient data | 7 | MC-3 | `R4.1, R4.2 (main), R4.4` Verified locally; `R4.3` Partial | [Netra_Screen_R4_Proof.pdf](Netra_Screen_R4_Proof.pdf) |
| **R5** | Telugu & Hindi support and accessible capture app | 5 | MC-4 | `R5.3, R5.4` Verified; `R5.1, R5.2` Partial | [Netra_Screen_R5_Proof.pdf](Netra_Screen_R5_Proof.pdf) |
| **NFR** | Performance (`< 3s` CPU), automated tests (`>= 60%`) & 1-command setup | 4 | MC-4 | `NFR.2, NFR.3` Verified; `NFR.1, NFR.4` Partial | [Netra_Screen_NFR_Proof.pdf](Netra_Screen_NFR_Proof.pdf) |

---

## 2. Requirement-by-Requirement Implementation, Logic & Proof

### R1: Health-Worker Capture App with Quality Guidance & Offline Queue (10 Points)

* **Logic Applied:**
  1. **Two-tier quality gate:** Live browser viewfinder (`LiveRetinaCamera.tsx` + `capture-quality.ts`) evaluates blur, brightness, and circular retinal field before capture; backend `image_qc.py` independently validates with OpenCV (`BLUR_THRESHOLD = 10.0`, `BRIGHTNESS_MIN = 40.0`, `BRIGHTNESS_MAX = 220.0`, `RETINA_CIRCLE_MIN_RATIO = 0.20`) and rejects ungradable scans with `HTTP 422`.
  2. **Deterministic enhancement:** Underexposed images can preview a conservative CLAHE derivative without overwriting the immutable original. Blurry images cannot be enhanced and always require a retake.
  3. **Offline resilience:** `offline-capture.ts` + `public/capture-worker.js` encrypts identifying intake fields, stores queued captures in IndexedDB with an idempotency `submission_id`, and retries automatically upon reconnect.
* **Key Files:**
  * `src/components/LiveRetinaCamera.tsx`, `src/capture-quality.ts`, `src/offline-capture.ts`, `public/capture-worker.js`
  * `src/pages/HealthWorker.tsx`, `services/backend/image_qc.py`, `services/backend/duplicate_eye.py`
  * `scripts/evaluate_r1_retake.py`, `docs/R1_RETAKE_EVALUATION.md`, `docs/r1_retake_comparison.png`
* **How It Is Covered & Proven:**
  * `tests/image_qc_test.py`, `tests/bilateral_test.py`, `tests/offline-capture-browser.cjs` (captures offline, reloads, reconnects, retries 503, reuses submission ID).
  * Controlled 20-pair benchmark (`docs/R1_RETAKE_EVALUATION.md`): **16 / 20 rejected before → 0 / 20 rejected after** (`100%` reduction across blur, dark, glare, small-field, and non-fundus fixtures).

---

### R2: Validated DR Grading with Calibrated Confidence (9 Points)

* **Logic Applied:**
  1. **Model & Contract Integrity:** `inference.py` loads `robust_efficientnet_b4_dr.pth` (`EfficientNet-B4`, `Dropout(0.4) + Linear(1792, 5)`, `380×380` RGB) and verifies the checkpoint `SHA-256` and preprocessing contract on startup.
  2. **Per-Grade Temperature Scaling:** `score_logits()` divides raw logits by class-specific temperatures (`[0.9284, 4.2732, 1.6511, 2.0767, 1.6706]`, fitted on IDRiD) before softmax, reducing overconfidence without altering predicted grades.
  3. **Automatic Uncertainty Routing:** `app.py` (`is_urgent()` + `uncertainty_for()`) flags predictions with calibrated confidence `< 0.60`, top-2 margin `< 0.12`, or normalized entropy `≥ 0.80`, logs an `uncertainty_review` event, and sorts urgent cases to the top of the doctor queue.
  4. **Retina-Bounded Grad-CAM + Fail-Closed Safety:** `gradcam.py` (`explain_visible()`) masks attention to the detected retinal circle and retries earlier feature layers (`-1, -2, -3`) if masking hides the map. If no layer yields `>= 16` visible pixels, it raises `NoSpatialSignal` (`HTTP 503`); no synthetic grades or blank heatmaps are ever returned.
* **Key Files:**
  * `services/ml/models/robust_efficientnet_b4_dr.pth`, `.meta.json`, `.calibration.json`
  * `services/ml/app.py`, `services/ml/inference.py`, `services/ml/gradcam.py`, `services/ml/calibration.py`, `services/ml/mc2_audit.py`
  * `src/components/ModelReliability.tsx`, `docs/MC2_EVALUATION_REPORT.md`, `docs/IDRiD-reliability.png`, `tests/mc2_demo.py`, `tests/mc2-browser.cjs`
* **Measured Proof:**
  * **APTOS 2019 Held-Out Test (`n = 701`, Best Epoch 18):** **QWK = `0.9109`** (`>= 0.80`), **Referable-DR Sensitivity = `94.53%`** (`>= 90%`, `TP=259, FN=15`), **Specificity = `93.68%`**, **ROC-AUC = `0.9819`**, **5-Class Accuracy = `84.59%`**.
  * **IDRiD Calibration Test (`n = 101`):** **ECE reduced `36.52% → 18.47%`**, **NLL `1.7493 → 1.3392`**, **Brier `0.8733 → 0.6720`** (exact-grade accuracy `40.59%` disclosed).
  * **Grad-CAM Audit (`tmp/mc2/audit.json`):** **101 / 101** IDRiD test scans visible (`65` on layer `-1`, `36` on layer `-2`, `1,116–26,476` visible pixels).
  * **End-to-End Uncertain Routing (`tmp/mc2/routing.json` + Edge `tests/mc2-browser.cjs`):** `IDRiD_002` dropped from `78.58%` raw to `35.58%` calibrated and automatically appeared in `Dr Demo`'s priority queue with `Uncertain prediction`, reliability modal, and Grad-CAM overlay verified in headless Edge.

---

### R3: Doctor Review, Referral & Follow-Up Workflow (7 Points)

* **Logic Applied:**
  1. **Urgency-Sorted Queue:** Doctor workspace (`Doctor.tsx`) polls every 15s and sorts `urgent` + `Pending` cases first (`case-filters.ts`).
  2. **Independent Review & Override Audit:** `doc_review()` preserves the AI prediction separately from `doctor_grade`, records `doctor_note`, and logs `grade_override` events in `db.case_events` whenever the clinician changes the grade.
  3. **Haversine + Overflow Referral & Printable Slip:** `routing.py` sorts registered doctors/hospitals by Haversine distance, skips queues `>= OVERFLOW_THRESHOLD` (`10`), falls back to the smallest pending queue, and `pdf_report.py` generates an in-memory ReportLab PDF referral slip with QR link.
  4. **Automatic Grade-Based Follow-Up:** `services/backend/seed/care_templates.json` defines validated grade intervals (`0: 365d`, `1: 180d`, `2: 90d`, `3: 30d`, `4: 7d`), and `follow_up.py` (`apply_grade_follow_up()`) derives `follow_up_date` & `follow_up_interval` automatically unless the doctor specifies a custom date. `patient_app/lib/config_reminders.dart` schedules local reminders on the Flutter app.
* **Key Files Created / Modified:**
  * `services/backend/app.py`, `services/backend/routing.py`, `services/backend/transfers.py`, `services/backend/pdf_report.py`, `services/backend/follow_up.py`
  * `services/backend/seed/care_templates.json` *(updated with grade `follow_up` intervals & lead days)*
  * `src/components/DoctorReviewPanel.tsx`, `src/components/ExerciseRecommendations.tsx`, `src/components/SavedCarePlan.tsx`, `src/components/CaseResultCard.tsx`
  * `patient_app/lib/config_reminders.dart`, `tests/r3_r4_gaps_test.py`, `tests/mongo_integration_test.py`
* **How It Is Covered & Proven:**
  * `tests/mongo_integration_test.py` verifies real MongoDB review, `grade_override` audit, nearest referral selection, and PDF generation.
  * `tests/r3_r4_gaps_test.py` verifies all 5 seeded grade templates (`365, 180, 90, 30, 7` days) automatically schedule `follow_up_date` and `follow_up_interval`.

---

### R4: Role-Based Access & Protection of Retinal Images and Patient Data (7 Points)

* **Logic Applied:**
  1. **Role-Based Access Control:** `auth.py` enforces JWT verification and `@role_required("health_worker" | "doctor" | "admin")` on every protected route, returning `403` for wrong roles (and `404` on cross-doctor ownership checks to conceal case existence).
  2. **Rate Limiting (`429` + `Retry-After`):** `rate_limit.py` uses shared MongoDB atomic counters (`find_one_and_update`) to enforce `429` + `Retry-After` on `/api/login`, `/api/hw/geocode` (`30/60s`), `/api/hw/enhance` (`30/60s`), `/api/hw/submit` (`30/60s`), `/api/doc/cases/<id>/generate-ai-draft` (`20/60s`), and `/api/doc/cases/<id>/review` (`30/60s`), alongside `_throttle` on `/api/v1/patient/*` auth routes.
  3. **Pseudonymous Storage & Encrypted PII:** `private_records.py` stores identifying patient fields as authenticated ciphertext (`PATIENT_DATA_KEY`) in a separate `case_identities` collection, while GridFS stores retinal images strictly under random UUID case IDs.
  4. **Metadata-Only Admin Audit & Pending Privacy:** `AdminAudit.tsx` views only non-clinical event metadata; pending QR links (`app.py:public_report`) withhold clinical details, images, and AI grades until reviewed.
* **Key Files Created / Modified:**
  * `services/backend/auth.py`, `services/backend/rate_limit.py`, `services/backend/private_records.py`, `services/backend/case_identity.py`, `services/backend/migrate_patient_identity.py`
  * `services/backend/app.py` *(updated with `rate_limit` across main endpoints)*, `src/pages/AdminAudit.tsx`
  * `docs/PATIENT_DATA_STORAGE.md`, `output/Netra-Screen-R4-Evidence-with-Images.docx`
  * `tests/r3_r4_gaps_test.py`, `tests/patient_identity_test.py`, `tests/public_report_pending_test.py`, `tests/mongo_integration_test.py`
* **How It Is Covered & Proven:**
  * `tests/r3_r4_gaps_test.py` verifies `429` + `Retry-After` on `/api/hw/geocode` and `/api/doc/cases/.../generate-ai-draft`.
  * `tests/patient_identity_test.py` and `tests/mongo_integration_test.py` verify encrypted PII separation, role `403` denials across all 3 roles, and metadata-only admin audit events.

---

### R5: Telugu & Hindi Support and Accessible Capture App (5 Points)

* **Logic Applied:**
  1. **Multi-Locale UI & TTS:** `AccessibilityBar.tsx` + `src/i18n/translations.ts` provide English, Telugu (`te-IN`), and Hindi (`hi-IN`) across intake, quality feedback, queue, and onboarding; `ListenToAlert.tsx` uses the Web Speech API to read alerts aloud in the active locale.
  2. **Mobile & Accessibility:** `r5-accessibility.css` ensures `360 px` phone-width layout without horizontal scroll; `CaptureOnboarding.tsx` provides a replayable 5-step first-run guide.
* **Key Files:**
  * `src/components/AccessibilityBar.tsx`, `src/components/ListenToAlert.tsx`, `src/components/CaptureOnboarding.tsx`, `src/i18n/I18nContext.tsx`, `src/i18n/translations.ts`, `src/r5-accessibility.css`, `tests/offline-capture-browser.cjs`
* **How It Is Covered & Proven:**
  * `tests/offline-capture-browser.cjs` verifies `360 px` zero-horizontal-scroll layout, Telugu/Hindi TTS utterance text & locale, and 5-step onboarding completion/replay.
  * Lighthouse Accessibility scored **100 / 100** and axe reported **0 violations** on the capture screen.

---

### NFR: Performance, Automated Tests & One-Command Setup (4 Points)

* **Logic Applied:**
  1. **CPU Inference Performance:** `scripts/benchmark_cpu.py` benchmarks real FastAPI `/predict` (decode + QC + EfficientNet-B4 + Grad-CAM) on CPU.
  2. **One-Command Verification & CI:** `scripts/verify.py --coverage` spins up isolated loopback MongoDB + CPU ML, runs all Python unit + real integration tests with branch coverage, and `.github/workflows/verify.yml` enforces `>= 60%` coverage.
  3. **One-Command Launch:** `Team-Demo.cmd` (Windows clean launcher) and `npm run dev` / `npm start` (`concurrently` via `scripts/dev.mjs`) start ML, API, and Web together.
* **Measured Proof:**
  * **CPU Benchmark:** Warmed median **`0.71 s`**, worst **`1.11 s`** (`< 3.0 s` target; cold first request `7.13 s` including model load).
  * **Verification Snapshot (`docs/verification-snapshot.json`):** **`72.89%`** branch-aware backend coverage (`>= 60%`), **`244`** Python tests, **`6`** real MongoDB/GridFS/CPU integrations, **`0`** skips, **`53`** web tests (`npm test`), and **`39`** Git-tracked Flutter tests.

---

## 3. What Remains (Outside Local Code Scope)

These items are **honestly disclosed** as operational/field tasks rather than code gaps:

1. **Live Field & Physical Device Checks:**
   * **R1.4:** Collect 20 real pre/post-retake image pairs from PHC health workers (`scripts/evaluate_r1_retake.py` currently uses 20 controlled synthetic pairs).
   * **R3.3:** Verify real regional eye-hospital directory availability beyond the seeded demo clinics.
   * **R3.4 & R5.2:** Test local reminder delivery and Telugu/Hindi TTS audio output on a physical Android phone.
   * **NFR.1 & NFR.4:** Benchmark capture app memory on a physical **2 GB RAM** Android phone and run `Team-Demo.cmd` on a clean machine.
2. **Submission Packaging:**
   * Capture 4 live demo screenshots into `docs/assets/screenshots/` and uncomment them in [README.md](../README.md).
   * Record the final 3-minute Phase-2 walkthrough video following [docs/SUBMISSION.md](SUBMISSION.md).
   * Tag the final submitted commit as `phase2-final` (`git tag phase2-final && git push origin phase2-final`).

---

## 4. Quick Reproduction Commands (For Evaluators)

```powershell
# 1. Start all services (ML + API + Web)
npm run dev
# Or one-command Windows demo with auto-seeding:
.\Team-Demo.cmd

# 2. Frontend build & unit tests
npm run build
npm test

# 3. R3.4 & R4.2 regression tests + R2 model/calibration tests
services\backend\.rag\.venv\Scripts\python.exe -m unittest tests/r3_r4_gaps_test.py tests/model_service_test.py tests/calibration_test.py

# 4. Full backend + real MongoDB/GridFS/CPU integration + coverage (>= 60%)
services\backend\.venv\Scripts\python.exe scripts/verify.py --coverage

# 5. CPU inference latency benchmark (< 3s)
services\ml\.venv\Scripts\python.exe scripts/benchmark_cpu.py
```
