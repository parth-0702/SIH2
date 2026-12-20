<div align="center">
  <img src="docs/assets/banner.svg" alt="Netra Screen — Clinician-supervised retinal screening, from capture to follow-up" width="100%"/>
  <h1>Netra Screen</h1>
  <p><strong>Clinician-supervised retinal screening, from capture to follow-up</strong></p>
  <p><em>Research and hackathon prototype. Not a clinically validated medical device. Doctors make all clinical decisions.</em></p>

  <p>
    <img src="https://img.shields.io/badge/Status-Research%20Prototype-amber" alt="Research prototype"/>
    <a href="https://github.com/parth-0702/SIH2/actions/workflows/verify.yml"><img src="https://github.com/parth-0702/SIH2/actions/workflows/verify.yml/badge.svg" alt="Verify workflow"/></a>
    <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=000" alt="React 19"/>
    <img src="https://img.shields.io/badge/TypeScript-5.9-3178C6?logo=typescript&logoColor=fff" alt="TypeScript"/>
    <img src="https://img.shields.io/badge/Vite-7-646CFF?logo=vite&logoColor=fff" alt="Vite"/>
    <img src="https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=fff" alt="Flask"/>
    <img src="https://img.shields.io/badge/FastAPI-ML%20Service-009688?logo=fastapi&logoColor=fff" alt="FastAPI"/>
    <img src="https://img.shields.io/badge/PyTorch-EfficientNet--B4-EE4C2C?logo=pytorch&logoColor=fff" alt="PyTorch"/>
    <img src="https://img.shields.io/badge/Flutter-Patient%20App-02569B?logo=flutter&logoColor=fff" alt="Flutter"/>
    <img src="https://img.shields.io/badge/MongoDB-GridFS-47A248?logo=mongodb&logoColor=fff" alt="MongoDB"/>
  </p>

  <p>
    <a href="docs/PHASE2_REQUIREMENTS.md">Phase 2 Evidence</a> ·
    <a href="docs/SUBMISSION.md">Demo Guide</a> ·
    <a href="docs/QUALITY_GATES.md">Quality Gates</a> ·
    <a href="patient_app/README.md">Patient App</a> ·
    <a href="DEPLOYMENT.md">Deployment</a>
  </p>
</div>

---

## Table of Contents

- [Problem and Solution](#problem-and-solution)
- [Key Features](#key-features)
- [Workflow and Architecture](#workflow-and-architecture)
- [Screenshots and Demo](#screenshots-and-demo)
- [AI Model and Evaluation](#ai-model-and-evaluation)
- [Tech Stack](#tech-stack)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Testing and Quality Gates](#testing-and-quality-gates)
- [Deployment Overview](#deployment-overview)
- [Privacy, Safety and Ethics](#privacy-safety-and-ethics)
- [Proposed Business Model](#proposed-business-model)
- [Roadmap](#roadmap)
- [Team, Contributing and License](#team-contributing-and-license)

---

## Problem and Solution

| Field Challenge | How Netra Screen Responds |
|---|---|
| **Ungradable field photos** (blur, poor lighting, off-center retina) | On-device photo checks and server OpenCV quality checks reject bad captures before grading and prompt immediate retake. |
| **Intermittent PHC connectivity** | React PWA queues captures offline in IndexedDB with encrypted PII and syncs automatically with idempotency IDs on reconnect. |
| **Overloaded specialists & uneven queues** | Haversine distance routing skips doctors at or above `OVERFLOW_THRESHOLD` (default `10`), falling back to the smallest pending queue; urgent/uncertain cases sort first. |
| **Overconfident AI predictions** | Per-grade temperature scaling calibrates confidence; scores `< 60%`, narrow margins, or high entropy automatically flag for priority doctor review. |
| **Black-box grading & outages** | Retina-bounded Grad-CAM (`retina_bounded_gradcam_v2`) highlights influential regions; unavailable weights/ML service fails closed (`HTTP 503`) with zero synthetic fallback. |
| **Disconnected patient follow-up** | Reviewed QR/PDF reports, grade-based follow-up dates, and a Flutter Android app for care plans, reminders, and activity/glucose logs. |

---

## Key Features

| Role | Implemented Capabilities |
|---|---|
| **Health Worker** | Bilateral (OD/OS) or single-eye intake with blur, brightness and field-of-view feedback after photo selection, deterministic CLAHE preview for underexposed scans, offline IndexedDB queue, English/Telugu/Hindi UI + TTS readout, 5-step onboarding, village geocoding, case forwarding. |
| **Doctor** | Urgency-sorted queue, side-by-side original & Grad-CAM toggle, reliability diagram modal, independent grade confirmation/override (`grade_override` audit), doctor-to-doctor transfers, evidence-cited care-plan drafting, printable ReportLab referral slip. |
| **Patient** | Public QR report (clinical details withheld while `Pending`), email invitation/onboarding, Flutter Android app with reviewed care plans, grade-based follow-up reminders, Health Connect / manual step tracking, and on-device chair-rise counter. |
| **AI / ML** | Private FastAPI + PyTorch EfficientNet-B4 service (`380×380` RGB), SHA-256 checkpoint & contract validation, IDRiD temperature scaling, retina-bounded Grad-CAM with earlier-layer fallback, fail-closed `HTTP 503` on missing signal or outage. |

---

## Workflow and Architecture

<img src="docs/assets/workflow.svg" alt="Netra Screen pipeline: Capture PWA, Quality Check, AI Grade + Grad-CAM, Doctor Review, Report, Patient App" width="100%"/>

<a id="architecture"></a>

### 1. System Architecture

<img src="docs/assets/arch-diagram.svg" alt="System Architecture Flowchart" width="100%"/>

<details>
<summary>View Mermaid source</summary>

```mermaid
flowchart LR
    Worker["Health Worker · React PWA"] -->|"Live QC & consent"| Queue["IndexedDB Offline Queue"]
    Queue -->|"Reconnect & sync"| API["Flask API · Auth, QC, Routing, RAG"]
    Worker -->|"Online capture"| API
    API -->|"Validated image"| Model["Private FastAPI · EfficientNet-B4 + Grad-CAM"]
    Model -->|"Grade, calibrated score & overlay"| API
    API --> Store[("MongoDB · Cases, Users, Audit, Plans")]
    API --> Identity[("MongoDB · Encrypted PII")]
    API --> Photos[("GridFS · Pseudonymous Scans")]
    API -->|"Optional lookup"| Geo["Geocoding · Nominatim / Photon"]
    API -->|"Optional mail"| Mail["SMTP / SendGrid"]
    API -->|"Guidelines + optional Gemini"| RAG["Care-Plan RAG"]
    Doctor["Doctor Web Workspace"] -->|"Review, grade & care plan"| API
    Admin["Admin Audit View"] -->|"Metadata-only events"| API
    API -->|"Reviewed report & plan"| Patient["QR Report & Flutter Patient App"]
```

</details>

### 2. End-to-End Sequence

<img src="docs/assets/sequence-diagram.svg" alt="End-to-End Sequence Diagram" width="100%"/>

<details>
<summary>View Mermaid source</summary>

```mermaid
sequenceDiagram
    actor HW as Health Worker
    participant API as Flask API
    participant QC as OpenCV QC
    participant ML as FastAPI ML
    actor Doc as Doctor
    actor Pat as Patient

    HW->>API: POST /api/hw/submit (eye photos, pseudonymous ID, place)
    API->>QC: check_quality() + duplicate_eye()
    alt Fails QC or duplicate
        QC-->>API: 422 Retake required
        API-->>HW: Prompt retake (no case saved)
    else Passes QC
        API->>ML: POST /predict
        ML-->>API: Grade, calibrated confidence, Grad-CAM PNG
        API->>API: Haversine + overflow routing + uncertainty check
        API-->>HW: Case ID + assigned doctor
        Doc->>API: Review case, confirm/override grade, save care plan
        API-->>Pat: Reviewed PDF/QR report + Flutter app care plan
    end
```

</details>

### 3. Doctor Routing & Priority Triage

<img src="docs/assets/routing-diagram.svg" alt="Doctor Routing and Priority Triage Flowchart" width="100%"/>

<details>
<summary>View Mermaid source</summary>

```mermaid
flowchart TD
    Start["Confirmed patient village coordinates"] --> Sort["Sort doctors by Haversine distance"]
    Sort --> Check{"Nearest doctor pending < OVERFLOW_THRESHOLD (10)?"}
    Check -->|"Yes"| Assign["Assign nearest doctor"]
    Check -->|"No"| Next{"More doctors to check?"}
    Next -->|"Yes"| Check
    Next -->|"No (all >= 10)"| Smallest["Fallback: assign doctor with smallest pending queue"]
    Assign --> Priority{"Grade >= 3 OR confidence < 60% OR uncertain?"}
    Smallest --> Priority
    Priority -->|"Yes"| Urgent["Mark urgent = true (top of doctor queue)"]
    Priority -->|"No"| Standard["Standard pending queue"]
```

</details>

### 4. Fail-Closed AI Safety Flow

<img src="docs/assets/safety-diagram.svg" alt="Fail-Closed AI Safety Flow" width="100%"/>

<details>
<summary>View Mermaid source</summary>

```mermaid
flowchart LR
    Req["Image passes OpenCV QC"] --> Call["Backend calls ML_SERVICE_URL /predict"]
    Call --> Valid{"Weights + SHA-256 + 5 probs + visible Grad-CAM valid?"}
    Valid -->|"Yes"| Save["Save prediction & provenance (doctor review mandatory)"]
    Valid -->|"No / Timeout / Empty Grad-CAM"| Fail["Return HTTP 503 · No grade, no heatmap, no synthetic fallback"]
```

</details>

---

## Screenshots and Demo

* Follow the 3-minute walkthrough in [docs/SUBMISSION.md](docs/SUBMISSION.md) or the [Phase 2 evidence index](docs/PHASE2_REQUIREMENTS.md).
* Calibration and retake benchmark visuals already in the repo: [IDRiD Reliability Diagram](docs/IDRiD-reliability.png) · [R1 Retake Comparison](docs/r1_retake_comparison.png).

> [!NOTE]
> Screenshots must use seeded synthetic demo data only (never real patient data).

<!-- TODO: Capture these 4 screens from the seeded local demo (Team-Demo.cmd / npm start) and save them under docs/assets/screenshots/:
  - docs/assets/screenshots/hw-capture.png          (Health worker bilateral capture and photo quality checks)
  - docs/assets/screenshots/doctor-review-gradcam.png (Doctor review with Grad-CAM overlay)
  - docs/assets/screenshots/patient-app.png         (Flutter patient app reviewed care plan)
  - docs/assets/screenshots/reviewed-pdf-report.png (Generated ReportLab PDF referral slip)
Then uncomment the markdown below:
![Health worker capture](docs/assets/screenshots/hw-capture.png)
![Doctor review with Grad-CAM](docs/assets/screenshots/doctor-review-gradcam.png)
![Patient app](docs/assets/screenshots/patient-app.png)
![Reviewed PDF report](docs/assets/screenshots/reviewed-pdf-report.png)
-->

---

## AI Model and Evaluation

<img src="docs/assets/metrics-card.svg" alt="Model evaluation metrics comparing APTOS 2019 (n=701) and IDRiD (n=101)" width="100%"/>

Active checkpoint: `services/ml/models/robust_efficientnet_b4_dr.pth` (`SHA-256: 70c4d541af43cd1f5ad2273abf557b5cea965b43ae0ddd934d97516f98e69e18`).  
See the [MC-2 evaluation report](docs/MC2_EVALUATION_REPORT.md) and [calibration notes](docs/calibration.md).

### APTOS 2019 Held-Out Test (`n = 701`, Best Epoch 18)

| Metric | Value | Notes |
|---|---:|---|
| Quadratic Weighted Kappa (QWK) | **0.9109** | `bestEpoch: 18` selected by validation macro F1 |
| Referable-DR Sensitivity (`P(2..4) ≥ 0.50`) | **94.53%** | `TP=259`, `FN=15` missed referable cases (`93.80%` argmax) |
| Referable-DR Specificity (`P(2..4) ≥ 0.50`) | **93.68%** | `TN=400`, `FP=27` (`93.91%` argmax) |
| Referable-DR ROC-AUC | **0.9819** | Average Precision: `0.9497` |
| 5-Class Exact Accuracy / Macro F1 | **84.59% / 0.6840** | Grade 3 sens `48.57%` (`n=35`); Grade 4 sens `48.15%` (`n=54`) |

### IDRiD Held-Out Test & Temperature Scaling (`n = 101`)

| Metric | Raw | Calibrated (`temperature-v1`) |
|---|---:|---:|
| Exact 5-Class Accuracy (`41 / 101`) | 40.59% | 40.59% *(grades preserved)* |
| Top-Label ECE (10 bins) | 36.52% | **18.47%** |
| Negative Log Likelihood (NLL) | 1.7493 | **1.3392** |
| Multiclass Brier Score | 0.8733 | **0.6720** |

**Explainability (Grad-CAM):** `explain_visible()` computes retina-bounded Grad-CAM (`retina_bounded_gradcam_v2`), masking outside the detected retinal disc and retrying earlier feature blocks (`-1`, `-2`, `-3`) if needed; `101/101` IDRiD test scans produced visible overlays (`65` layer `-1`, `36` layer `-2`).

> [!WARNING]
> **Limitations:** `clinicallyValidated: false` and `patientLevelSeparation: false`. Exact-grade accuracy on external IDRiD photographs is **40.59%** with **18.47%** residual ECE, and APTOS Grade 3/4 test sensitivities are under 50%. Grad-CAM shows post-hoc relative influence, not lesion boundaries (`lesionAwareGrading: false`). Doctor review is mandatory for every case.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend Web / PWA** | React 19, TypeScript 5.9, Vite 7, Tailwind CSS v4, React Router v7, Three.js / `@react-three/fiber`, GSAP, IndexedDB, Web Speech API |
| **Backend API** | Python, Flask, Flask-CORS, PyMongo / GridFS, PyJWT, bcrypt, OpenCV (`opencv-python-headless`), ReportLab, `itsdangerous`, ChromaDB / `sentence-transformers` / `google-genai` (optional) |
| **ML Inference Service** | FastAPI, Uvicorn, PyTorch, `torchvision` (EfficientNet-B4), Pillow, NumPy |
| **Patient Mobile App** | Flutter / Dart, `flutter_secure_storage`, `app_links`, `health` (Health Connect), `google_mlkit_pose_detection`, `flutter_local_notifications` |
| **Hosting Targets** | Vercel (Frontend), Render + Gunicorn (Backend), Hugging Face Docker Space (Private ML), MongoDB Atlas |

---

## Repository Structure

<details>
<summary>Expand repository tree</summary>

```text
SIH2/
├── src/                        # React + TypeScript + Vite PWA
│   ├── App.tsx                 # Landing page and workspace entry
│   ├── main.tsx                # Router + AuthProvider
│   ├── api.ts                  # Typed fetch client for backend
│   ├── auth-context.tsx        # JWT auth context
│   ├── offline-capture.ts      # IndexedDB offline queue & encrypted PII
│   ├── pages/                  # Login, HealthWorker, Doctor, AdminAudit, ScanReport, PatientStart
│   └── components/             # CaseResultCard, DoctorReviewPanel, ExerciseRecommendations, EyeCapture, etc.
├── services/
│   ├── backend/                # Python Flask API
│   │   ├── app.py              # Main API routes
│   │   ├── config.py           # Thresholds & constants
│   │   ├── db.py               # MongoDB & GridFS helpers + indexes
│   │   ├── auth.py             # JWT & @role_required guards
│   │   ├── routing.py          # Haversine + overflow doctor assignment
│   │   ├── image_qc.py         # OpenCV quality checks + CLAHE
│   │   ├── model_service.py    # Validated bridge to private ML service
│   │   ├── patient_api.py      # /api/v1/patient/* & invite retry routes
│   │   ├── care_rag.py         # Guideline retrieval & optional Gemini drafts
│   │   ├── follow_up.py        # Grade-based follow-up date derivation
│   │   ├── rate_limit.py       # Shared MongoDB 429 rate counters
│   │   ├── private_records.py  # Authenticated encryption for PII
│   │   ├── pdf_report.py       # ReportLab PDF generator
│   │   └── seed.py / seed_templates.py
│   └── ml/                     # Private FastAPI + PyTorch ML service
│       ├── app.py              # /health & /predict endpoints
│       ├── inference.py        # EfficientNet-B4 + contract/SHA-256 verification + calibration
│       ├── gradcam.py          # Retina-bounded Grad-CAM v2
│       └── models/             # Checkpoint .pth, .meta.json, .calibration.json
├── patient_app/                # Flutter Android patient companion app
├── docs/                       # Reports, calibration notes, SVG assets, proof PDFs
├── scripts/                    # verify.py, benchmark_cpu.py, evaluate_r1_retake.py, dev.mjs
├── tests/                      # Python unittest, Node tests, Playwright browser tests
├── Team-Demo.cmd               # One-command Windows launcher
├── deploy_hf.py                # Private Hugging Face Space packager
├── render.yaml / vercel.json   # Hosted deployment configs
└── package.json
```

</details>

---

## Getting Started

### Prerequisites
* **Windows Team Demo:** Git, Node.js 24, `uv`, and MongoDB Community Server running on port `27017`.
* **Manual Setup:** PowerShell, Node.js 24, Python 3.12 (or 3.14 with compatible PyTorch wheels), and MongoDB.

<a id="quick-start"></a>

### Windows team demo

```powershell
.\Team-Demo.cmd
```

The first run downloads Python 3.12 and dependencies, seeds **netrascreen_team_demo** on loopback, lists staff usernames and starts the web app, API and CPU model. Open the printed **Netra-Screen web URL** after all three services start. It defaults to http://127.0.0.1:5174 and selects free ports when another app is running. Offline captures belong to the browser and port where you saved them. Sync them before switching ports. Use synthetic records only. Stop with Ctrl+C. Run `.\Team-Demo.cmd setup` after dependency changes or an interrupted install.

Every teammate can use the **Quick Demo Account** dropdown after running `Team-Demo.cmd` or seeding a local MongoDB database and starting `npm run dev`. It fills the selected username and the locally generated password for health workers, doctors, and administrators. The passwords come from the ignored `.netra/.env`; explicit environment settings take precedence. Each teammate generates their own credentials through the seeder. The seeder leaves existing passwords unchanged, so manually changed passwords may still need to be entered manually. For a shared development database, keep demo-only mappings in the ignored `.env.development.local`. Local Vite serves passwords to the same browser origin on loopback. Anyone using that computer can read these demo credentials. Public builds require manual sign-in or a password manager.

For a shared development database, get the current demo passwords from the team through a private channel and place them in the ignored `.netra/shared-demo/.env` file on your machine:

```dotenv
DEMO_WORKER_PASSWORD=
DEMO_DOCTOR_PASSWORD=
DEMO_ADMIN_PASSWORD=
```

Open the local Vite sign-in page and choose the account under **Quick Demo Account**. These role passwords take precedence over older shared demo settings. Reload the page after replacing this file when the shared passwords rotate.

For the audit demo, open `/admin` while signed out or choose **Administrator** on the login form. Demo mode fills `demo.admin` and its masked password. Click **Sign in** to filter up to 100 recent events, inspect template counts, end staff sessions and include or exclude referral sites. Hospital availability needs manual confirmation.

The local start script creates a persistent patient-data key under the ignored `.netra/` directory. A deployed API requires a stable `PATIENT_DATA_KEY` supplied through its secrets settings. For an existing database, follow the [R4.4 migration and verification steps](docs/PATIENT_DATA_STORAGE.md).

### Manual Setup

1. **Install frontend dependencies (once):**
   ```powershell
   npm ci
   ```
2. **Install backend and private ML service (once):**
   ```powershell
   python -m venv services/backend/.venv
   services/backend/.venv/Scripts/python -m pip install -r services/backend/requirements.txt
   npm run setup:ml
   $env:ML_SERVICE_URL = "http://127.0.0.1:5002"
   ```
3. **Seed the database (once — prefer local MongoDB; Atlas `mongodb+srv://` is refused unless `ALLOW_ATLAS_SEED=1`):**
   ```powershell
   $env:MONGODB_URI = "mongodb://127.0.0.1:27017"
   $env:MONGODB_DB_NAME = "netrascreen"
   services/backend/.venv/Scripts/python services/backend/seed.py
   ```
   To update care templates (`services/backend/seed/care_templates.json`) and catalog (`services/backend/seed/message_catalog.json`):
   ```powershell
   services/backend/.venv/Scripts/python services/backend/seed_templates.py --confirm
   ```
4. **Start all three services with one command (`ML` `:5002`, `API` `:5001`, `Web` `:5174`):**
   ```powershell
   npm run dev
   ```
   *(Or `npm start`. To run terminals separately: `npm run ml`, `npm run backend`, `npm run web`.)*

## Check Phase 2 locally

1. Start the demo with `Team-Demo.cmd`. Change language on the health worker screen. Select **New Screening** and try a dark photo. **Listen** reads the quality warnings. After grading, open a pending case and select **Listen** to hear its priority. If the selected browser voice is missing, the capture app plays local audio. Enable offline capture while connected to cache all 27 clips.
2. Review a case with patient coordinates and choose referral. The slip lists the nearest eye hospital in the [local directory](services/backend/seed/eye_hospitals.json) by straight-line distance. The database contains ten sites and has no live availability information. Confirm the destination before travel.
3. Save the reviewed grade and inspect the follow-up date and reminder dates. The example intervals are demo settings. The patient app schedules future alerts on configuration sync when reminders are enabled. Allow Android notifications for delivery.
4. For the local performance, access control, browser and mobile checks, see [verification commands](docs/QUALITY_GATES.md) and the [PDF checklist](docs/PHASE2_REQUIREMENTS.md).

## Demo Credentials

Use these seeded accounts only on an isolated demo instance. Start with `priya.hw` and open the assigned doctor’s account after submission.

| Role | Name | Username | Password variable | Place |
|------|------|----------|----------|-------|
| Health Worker | Priya Sharma | `priya.hw` | `DEMO_WORKER_PASSWORD` | Anandpur PHC |
| Health Worker | Ravi Kumar | `ravi.hw` | `DEMO_WORKER_PASSWORD` | Bhavani Village Health Centre |
| Health Worker | Meena Devi | `meena.hw` | `DEMO_WORKER_PASSWORD` | Suryapet Primary Centre |
| Doctor | Dr. Arjun Rao | `arjun.doc` | `DEMO_DOCTOR_PASSWORD` | Hyderabad District Hospital |
| Doctor | Dr. Sunita Patel | `sunita.doc` | `DEMO_DOCTOR_PASSWORD` | Warangal Eye Care Centre |
| Doctor | Dr. Mohammed Irfan | `irfan.doc` | `DEMO_DOCTOR_PASSWORD` | Nalgonda District Eye Hospital |
| Doctor | Dr. Kavitha Reddy | `kavitha.doc` | `DEMO_DOCTOR_PASSWORD` | Karimnagar Retina Clinic |

> Login at **http://127.0.0.1:5174/login**
> Health workers are redirected to `/health-worker`, doctors to `/doctor`.

---

<details>
<summary>Environment variables (.env.example names only) and config.py thresholds</summary>

* **Core / Auth / DB:** `MONGODB_URI`, `MONGODB_DB_NAME`, `SECRET_KEY`, `PATIENT_DATA_KEY`, `DEMO_WORKER_PASSWORD`, `DEMO_DOCTOR_PASSWORD`, `DEMO_ADMIN_PASSWORD`, `ALLOW_ATLAS_SEED`
* **ML Service:** `ML_SERVICE_URL`, `ML_HF_TOKEN`, `ML_SERVICE_TIMEOUT_SECONDS`, `MODEL_PATH`, `MODEL_MIN_CONFIDENCE`
* **Frontend / Public URLs:** `VITE_API_BASE_URL`, `VITE_SUBMISSION_TIMEOUT_MS`, `VITE_ENABLE_DEMO_AUTOFILL`, `VITE_COMPETITION_MODE`, `PUBLIC_APP_URL`, `APP_PUBLIC_URL`, `PUBLIC_REPORT_BASE_URL`, `API_PUBLIC_URL`, `PATIENT_ONBOARDING_URL`, `PATIENT_APP_DOWNLOAD_URL`
* **QC & Geocoding:** `RETINA_WARM_MIN_RATIO`, `RETINA_COOL_MAX_RATIO`, `RETINA_RED_DOMINANCE_MIN`, `RETINA_HUE_PEAK_MIN`, `RETINA_EDGE_MAX_RATIO`, `GEOCODING_BASE_URL`, `GEOCODING_FALLBACK_URL`, `GEOCODING_USER_AGENT`, `GEOCODING_COUNTRY_CODES`
* **Notifications (Optional):** `NOTIFICATIONS_ENABLED`, `NOTIFICATIONS_SYNC`, `SENDGRID_API_KEY`, `SENDGRID_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS`
* **Clinical RAG & Optional Media:** `RAG_ENABLED`, `RAG_VECTOR_ENABLED`, `RAG_DB_DIR`, `GEMINI_API_KEY`, `GEMINI_CARE_MODEL`, `D_ID_API_KEY`, `D_ID_API_BASE`

**Thresholds (`services/backend/config.py`):** `BLUR_THRESHOLD = 10.0`, `BRIGHTNESS_MIN = 40.0`, `BRIGHTNESS_MAX = 220.0`, `RETINA_CIRCLE_MIN_RATIO = 0.20`, `URGENT_GRADE_THRESHOLD = 3`, `URGENT_CONFIDENCE_THRESHOLD = 0.60`, `OVERFLOW_THRESHOLD = 10`.

</details>

---

## Doctor photo walkthrough

1. Upload a front-facing photo with closed lips in **My profile**. Open an assigned case and select **Record visual walkthrough**.
2. Choose **Voice + photo**, record your explanation and select **Stop & preview**.
3. Tap the centre of the lips on the square photo. Adjust the line to match their width and select **Preview animated photo**. Press **Play** to check the motion before selecting **Save for patient app**.
4. For a saved voice note with a still photo, use **View / update walkthrough** and **Animate and update walkthrough**. Older non-WAV recordings need a new voice recording.

The local option uses the application server and does not send the photo or recording to D-ID. It generates a silent WebM clip from the recorded voice level and frequency changes. The original voice controls playback. Mouth movement is approximate. Use **Camera + Voice** to record actual lip movements. Optional D-ID rendering requires separate consent and a server key. Patients can view published explanations after review.

## Testing and Quality Gates

See [docs/QUALITY_GATES.md](docs/QUALITY_GATES.md) and [docs/verification-snapshot.json](docs/verification-snapshot.json) for full CI and local verification commands.

```powershell
npm run build
npm test
services/backend/.venv/Scripts/python -m pip install -r tests/patient_requirements.txt
services/backend/.venv/Scripts/python -m unittest tests/image_qc_test.py tests/model_service_test.py
services/backend/.venv/Scripts/python scripts/verify.py --coverage
services/backend/.venv/Scripts/python tests/ml_contract.py
services/backend/.venv/Scripts/python scripts/benchmark_cpu.py
```

* [Latest recorded verification](docs/verification-snapshot.json) includes 255 Python tests, six live integrations, zero skips, 73.8% branch-aware backend coverage, 56 web tests and 50 Flutter tests. Lighthouse scored the capture page 100/100. CPU model startup took 3.082 s and the first grading request took 0.664 s. The next 12 requests had a 0.627 s median and 0.920 s maximum.
* **Bilateral & Browser Checks:** `services/backend/.venv/Scripts/python.exe tests/bilateral_test.py`, `node tests/bilateral-browser.cjs`, `node tests/offline-capture-browser.cjs` (requires Playwright + Microsoft Edge after `npm run build`).

---

## Deployment Overview

* **Frontend (`vercel.json`):** React/Vite SPA on Vercel (`VITE_API_BASE_URL` pointing to Render).
* **Backend (`render.yaml`):** Flask + Gunicorn (`--workers 1 --threads 8 --timeout 120`, `RAG_VECTOR_ENABLED="false"` to fit free-tier memory with lexical RAG).
* **Private ML Service (`deploy_hf.py`):** Packages the verified EfficientNet-B4 checkpoint, calibration JSON, and FastAPI app into a private Hugging Face Docker Space (`uv run deploy_hf.py`).
* **Database:** MongoDB Atlas + GridFS (`MONGODB_URI`, `PATIENT_DATA_KEY`).

---

## Privacy, Safety and Ethics

**QR codes and report links** use `PUBLIC_REPORT_BASE_URL` or fall back to `PUBLIC_APP_URL`. Local links stay on the demo installation. To open a link on a phone, configure a reachable HTTPS frontend connected to the same API. Only a linked patient, the submitting health worker or the assigned doctor can see a reviewed report, image or PDF. A patient signs in with the activated account email and password. A pending link only shows review status.

* **Authentication & RBAC:** `bcrypt` (cost factor 12) password hashing, JWT auth, and server-side `@role_required(...)` guards (Health Worker, Doctor, Admin). No public staff signup; patient access requires single-use email invitation or existing account.
* **Pseudonymous Images & Encrypted PII:** GridFS stores retinal scans under random case IDs; identifying patient details are encrypted in a separate collection (`services/backend/private_records.py`) and encrypted in the offline IndexedDB queue.
* **Rate Limiting & Pending Privacy:** Shared MongoDB rate counters (`services/backend/rate_limit.py`) return `HTTP 429` + `Retry-After` on login and high-cost endpoints. Public QR links withhold clinical details, images, and AI grades while `Pending`.
* **Operational Limits:** OpenCV QC is heuristic (`15 MB` file cap, `QC_MAX_DIMENSION` resize); Nominatim geocoding is for explicit lookups only (`1 req/s`); `100-patient simulation` is isolated per worker; `SECRET_KEY` rotates on restart if unset.

---

## Proposed Business Model

> [!NOTE]
> **Proposed, not validated:** The model below is an illustrative concept for future rural screening partnerships. No paying partners, contracts, or revenue exist.

* **Concept:** Pay-per-completed-screening **B2B2C** model with primary health clinics, NGOs, and diagnostic chains (illustrative target: clinic intake + specialist review + patient follow-up bundled per completed case, with free-tier/grant-subsidized pilot pricing for public PHCs).

| Illustrative Component | Proposed Role (Not Validated) |
|---|---|
| **PHC / NGO Screening Fee** | Per-completed-case platform & triage fee |
| **Specialist Review Share** | Per-review payout to participating ophthalmologist |
| **Platform Operations** | Hosting, storage, and QA maintenance margin |

---

## Roadmap

> **Proposed, not committed:** Dates and milestones are illustrative planning stages.

<img src="docs/assets/roadmap-diagram.svg" alt="Proposed Roadmap Timeline" width="100%"/>

<details>
<summary>View Mermaid source</summary>

```mermaid
flowchart LR
    D["1. Discovery (Done in Prototype)<br/>QC, Offline PWA, Grad-CAM, Triage"] --> P["2. Supervised PHC Pilot (Proposed)<br/>Field retakes, 2 GB phone & hospital dir"]
    P --> C["3. Clinical Validation (Proposed)<br/>Patient-separated prospective cohort"]
    C --> B["4. First Paying Partner (Proposed)<br/>NGO / diagnostic chain rollout"]
```

</details>

---

## Team, Contributing and License

* **Team:** **#Arjuna** (`HWA26-4KQ6`) — repository contributors: **Oza Parth Bharat** and **Manav206** (`manavlakhnai`).
* **Contributing:** Fork or branch from `main`, keep clinical/safety boundaries intact, and run `npm run build`, `npm test`, and `scripts/verify.py` before opening a pull request.
* **License:** No `LICENSE` file is currently present in this repository (all rights reserved by default until a license is added).
