# Netra-Screen — diabetic retinopathy screening and referral

A health worker can submit one or both retinal photographs, see why an image needs a retake, and route a case to a specialist. The doctor reviews each eye and decides the final grade and follow-up. The patient can then access the reviewed report and care plan.

**[Phase 2 requirements and evidence](docs/PHASE2_REQUIREMENTS.md)** · [Demo](docs/SUBMISSION.md) · [Run the checks](docs/QUALITY_GATES.md) · [Patient app](patient_app/README.md) · [Deployment](DEPLOYMENT.md)

## Architecture

```mermaid
flowchart LR
    Worker["Health worker · React PWA"] -->|"Live quality guidance and consent"| Queue["IndexedDB offline capture queue"]
    Queue -->|"Reconnect and retry with submission ID"| API["Flask API · identity, image QC and routing"]
    Worker -->|"Online capture"| API
    API -->|"Quality-approved image"| Model["Private FastAPI · EfficientNet-B4, temperature scaling and Grad-CAM"]
    Model -->|"Grade, uncertainty and overlay"| API
    API --> Store[("MongoDB · cases, users, audit events and care plans")]
    API --> Identity[("MongoDB · encrypted case identities")]
    API --> Photos[("GridFS · case-ID retinal files")]
    Doctor["Doctor workspace"] -->|"Assigned queue, grade and referral"| API
    Admin["Admin audit view"] -->|"Recent metadata-only events"| API
    API -->|"Reviewed report and approved plan"| Patient["Patient portal and Flutter app"]
```

This research prototype connects a React workstation and Flutter patient app to a Flask API, MongoDB/GridFS and a private FastAPI inference service. If verified inference is unavailable, submission fails with a service error. The system never substitutes a generated grade.

On 101 held-out IDRiD photographs, exact-grade accuracy was **41/101 (40.59%)**. Temperature scaling reduced expected calibration error from **36.52% to 18.47%** while preserving the grades. The model still makes substantial errors. Doctor review is required and clinical suitability remains unestablished.

## Quick Start

### Windows team demo

Install Git, Node.js 24, uv and MongoDB Community Server. Start the local MongoDB service on port 27017. In PowerShell, from the cloned repository, run

```powershell
.\Team-Demo.cmd
```

The first run downloads Python 3.12 and dependencies, seeds **netrascreen_team_demo** on loopback, prints new demo logins and starts the web app, API and CPU model. Open http://127.0.0.1:5174. Use synthetic records only. Stop with Ctrl+C. Run `.\Team-Demo.cmd setup` after dependency changes or an interrupted install.

For the admin audit demo, set `DEMO_ADMIN_PASSWORD` in the shell before the first seed and sign in as `demo.admin` with the Administrator role. The seed accepts 12–72 UTF-8 bytes and leaves existing accounts intact.

The local start script creates a persistent patient-data key under the ignored `.netra/` directory. A deployed API requires a stable `PATIENT_DATA_KEY` supplied through its secrets settings. For an existing database, follow the [R4.4 migration and verification steps](docs/PATIENT_DATA_STORAGE.md).

The checkpoint and calibration profile ship with Git. No training datasets, private environment files or Gemini key are needed. Choose **Use local guidelines without AI** for local-only drafting. **Generate draft** opens cited templates first and requests personalization separately when configured. The launcher ignores Python dotenv files. Only set GEMINI_API_KEY in the current shell if you intend to enable external generation. Do not commit keys.

The optional Android project uses Flutter 3.47.4 in CI. See [patient setup](patient_app/README.md). For separate development environments use the manual steps below.

For a local Windows demo use PowerShell, Node.js 24, Python 3.12 or 3.14 with compatible PyTorch wheels, and a running MongoDB server. Keep the same terminal for the environment variables below. Use only demonstration data.

### 1. Install frontend dependencies (once)
```powershell
npm ci
```

### 2. Install the backend and private model service (once)
```powershell
python -m venv services/backend/.venv
services/backend/.venv/Scripts/python -m pip install -r services/backend/requirements.txt
npm run setup:ml
$env:ML_SERVICE_URL = "http://127.0.0.1:5002"
```

### 3. Seed the database (once — prints all demo credentials)

Prefer a **local** MongoDB URI. The seed script refuses Atlas cloud SRV URIs unless `ALLOW_ATLAS_SEED=1`.

```powershell
$env:MONGODB_URI = "mongodb://127.0.0.1:27017"
$env:MONGODB_DB_NAME = "netrascreen"
services/backend/.venv/Scripts/python services/backend/seed.py
```

Re-running account seed skips existing usernames (no duplicates). Care templates and the approved message catalog are loaded by `seed_templates.py` (also invoked from `seed.py` and backend startup when Mongo is available). Prefer a local Mongo URI; Atlas (`mongodb+srv://…`) is refused unless `ALLOW_ATLAS_SEED=1`.

### Care templates and patient messages (no admin UI)

There is no runtime admin panel. Defaults come from seed JSON:

- Edit `services/backend/seed/care_templates.json` and `services/backend/seed/message_catalog.json`
- Re-run:
```powershell
services/backend/.venv/Scripts/python services/backend/seed_templates.py --confirm
```
Seed inserts missing draft templates without overwriting existing documents, upserts catalog text for the seeded version, and promotes each seed key to **active + clinically validated** only when no usable active template already exists for that key. Unapproved catalog rows (`needs_review: true`) stay hidden from patients.

If `mongod` is not running locally:
```powershell
# Windows (MongoDB Server installed)
mongod --dbpath "C:\data\db"
```
Unit tests use mongomock / fakes and do not need a live MongoDB.

### 4. Start all three services

Run this from the project root after setup.

```powershell
npm start
```

Open the **Netra-Screen web URL** printed by the launcher and keep the terminal open. `npm start` and `npm run dev` prefer ports 5174, 5001 and 5002. When any are busy, the launcher selects free ports and connects the services automatically. Press Ctrl+C to stop all three services. If any service exits, the others stop too.

### Optional separate terminals

#### ML service (Terminal 1)
```powershell
npm run ml
```
ML service runs at **http://127.0.0.1:5002**. Set the environment variable above or put
`ML_SERVICE_URL=http://127.0.0.1:5002` in the local `.env` before the backend starts.

#### Backend (Terminal 2)
```powershell
npm run backend
```
Backend runs at **http://127.0.0.1:5001**

#### Frontend (Terminal 3)
```powershell
npm run web
```
Frontend runs at **http://127.0.0.1:5174**

---

## Demo Credentials

Use these seeded accounts only on an isolated demo instance. Start with `priya.hw` and open the assigned doctor’s account after submission.

| Role | Name | Username | Password | Place |
|------|------|----------|----------|-------|
| Health Worker | Priya Sharma | `priya.hw` | `Netra@HW1` | Anandpur PHC |
| Health Worker | Ravi Kumar | `ravi.hw` | `Netra@HW2` | Bhavani Village Health Centre |
| Health Worker | Meena Devi | `meena.hw` | `Netra@HW3` | Suryapet Primary Centre |
| Doctor | Dr. Arjun Rao | `arjun.doc` | `Netra@Doc1` | Hyderabad District Hospital |
| Doctor | Dr. Sunita Patel | `sunita.doc` | `Netra@Doc2` | Warangal Eye Care Centre |
| Doctor | Dr. Mohammed Irfan | `irfan.doc` | `Netra@Doc3` | Nalgonda District Eye Hospital |
| Doctor | Dr. Kavitha Reddy | `kavitha.doc` | `Netra@Doc4` | Karimnagar Retina Clinic |

> Login at **http://127.0.0.1:5174/login**
> Health workers are redirected to `/health-worker`, doctors to `/doctor`.

---

## Project Structure

```
SIH2/
├── src/                        # Frontend (React + TypeScript + Vite)
│   ├── App.tsx                 # Landing page and workspace entry
│   ├── main.tsx                # Router + AuthProvider
│   ├── api.ts                  # Typed fetch client for backend
│   ├── auth-context.tsx        # JWT auth context
│   ├── dash.css                # Dashboard styles
│   ├── dash-utils.tsx          # Shared badges, labels, helpers
│   ├── pages/
│   │   ├── Login.tsx           # /login
│   │   ├── HealthWorker.tsx    # /health-worker
│   │   └── Doctor.tsx          # /doctor
│   └── components/
│       ├── CaseResultCard.tsx  # Shared case detail modal
│       ├── DoctorReviewPanel.tsx  # Doctor review form
│       ├── SimulationPanel.tsx    # 100-patient simulation
│       └── Chrome.tsx          # Navigation (+ Login link)
│
└── services/backend/           # Python Flask backend
    ├── app.py                  # All API routes
    ├── config.py               # ← ALL thresholds and constants
    ├── db.py                   # SQLite schema + query helpers
    ├── auth.py                 # JWT generation + decorators
    ├── routing.py              # Haversine doctor assignment
    ├── image_qc.py             # OpenCV quality checks
    ├── model_service.py        # Validated bridge to the private ML service
    ├── pdf_report.py           # ReportLab PDF generator
    ├── seed.py                 # Demo account seeder
    └── requirements.txt
```

---

## How Routing Works

1. The health worker enters a village/place, explicitly runs a lookup, and confirms one returned match. Latitude/longitude stay hidden from the form.
2. The backend verifies a short-lived signed selection and uses its coordinates. A changed or ambiguous place must be searched and confirmed again.
3. All doctors are sorted by **Haversine distance from the resolved patient place**.
4. The nearest doctor is assigned **unless** their pending count ≥ `OVERFLOW_THRESHOLD` (default: 10).
5. If the nearest is full, the system tries the next-nearest, and so on.
6. If **all** doctors are over threshold, the one with the **smallest queue** is assigned.
7. The resolved place, routing distance, queue decision and reason are recorded and shown in the UI.

---

## Configuration

All tunable values are in **`services/backend/config.py`**:

| Setting | Default | Purpose |
|---------|---------|---------|
| `BLUR_THRESHOLD` | `10.0` | Min Laplacian variance (fundus-calibrated focus check) |
| `BRIGHTNESS_MIN` | `40.0` | Min mean pixel intensity |
| `BRIGHTNESS_MAX` | `220.0` | Max mean pixel intensity |
| `RETINA_CIRCLE_MIN_RATIO` | `0.20` | Min detected retinal-field / image area ratio |
| `URGENT_GRADE_THRESHOLD` | `3` | Grade ≥ this → urgent |
| `URGENT_CONFIDENCE_THRESHOLD` | `0.60` | Confidence < this → urgent |
| `OVERFLOW_THRESHOLD` | `10` | Max pending before skipping doctor |

### Patient status email (optional)

When a health worker enters a patient email **and** records consent, Netra-Screen queues status emails (received, reassigned, report ready, referral). Configure SMTP in `.env` (see `.env.example`):

| Variable | Example | Purpose |
|----------|---------|---------|
| `SMTP_HOST` | `smtp.gmail.com` | SMTP server |
| `SMTP_PORT` | `587` | Port |
| `SMTP_USER` | `navixa55@gmail.com` | Login user |
| `SMTP_PASSWORD` | *(Gmail App Password)* | Never commit |
| `SMTP_FROM` | `navixa55@gmail.com` | From address |
| `SMTP_USE_TLS` | `true` | STARTTLS |
| `NOTIFICATIONS_ENABLED` | `true` | Master switch |
| `APP_PUBLIC_URL` | frontend origin | Report + unsubscribe base |
| `API_PUBLIC_URL` | backend origin | Unsubscribe when `/api` is not proxied |

If mail delivery is unconfigured, cases still save. The outbox records the notification as skipped and encrypts the delivery details. The server records the event ID and skip reason.

**QR codes & patient email report links** use `PUBLIC_REPORT_BASE_URL` (default `https://netrascreen.vercel.app`). Never set that to `127.0.0.1` — phones cannot open loopback. For a link opened on any network to show the case, local `MONGODB_URI` must be the **same MongoDB Atlas database** as Render (not only `mongodb://127.0.0.1`).

---

## Model status

`services/backend/model_service.py` exposes:
```python
predict(image_input) -> {"grade": int, "confidence": float, "heatmap_bytes": bytes,
                         "class_probabilities": dict, "model_version": str,
                         "explanation_type": "retina_bounded_gradcam_v2",
                         "lesion_aware_grading": false}
```
It calls the private `services/ml` API configured by `ML_SERVICE_URL`, validates the returned grade, five class probabilities, confidence, checkpoint version and retina-bounded PNG Grad-CAM, and stores provenance with the case. The overlay is masked to the largest detected retinal field before morphology so pixels outside that field remain transparent. Grad-CAM is post-hoc predicted-grade influence; it is not lesion segmentation and is not fed back into grading. Missing weights or an unavailable service returns HTTP 503; there is no synthetic fallback. Existing placeholder cases remain clearly labelled as legacy output.

When an upload is underexposed, the health-worker UI can request a deterministic conservative CLAHE derivative. The original is never overwritten. Original and derivative are shown together, the operator explicitly chooses the inference image, and an enhanced submission is accepted only when it exactly matches the server-generated transformation and the original has no non-darkness QC failure. Both images, hashes, parameters, QC values and the selection are retained for audit. Enhancement is not clinically validated and does not prove preservation of findings.

Blur is never repaired or bypassed. If blur is present, the UI offers only retake/replace because enhancement cannot reconstruct retinal detail that was not captured.

The repository includes the hash-verified EfficientNet-B4 research checkpoint, its provenance sidecar, and the Grad-CAM path. The bundled checkpoint uses a separate IDRiD temperature profile. The model reports whether scaling ran. Doctor review remains mandatory. See [calibration results and limitations](docs/calibration.md). See [services/ml/README.md](services/ml/README.md).

---

## Security Notes

- Passwords are hashed with **bcrypt** (cost factor 12).
- Staff routes require authentication. The public QR report uses a bearer link. Anyone with the link can see the reviewed report, so treat it as private. Pending reports withhold clinical details and images.
- Roles are checked with `@role_required(...)` decorators — not just UI hiding.
- Staff demo accounts are seeded. Patient access uses an invitation or an existing account.
- No SMS or WhatsApp. Optional patient status email uses SMTP when configured; doctors never receive `patient_email` in API responses.

---

## Limits and behavior

- This is a local demonstration, not a clinically validated system or a production deployment.
- OpenCV runs on form submission. Blur, brightness, and circular-field checks are configurable heuristics. A textured circle can pass: this is not reliable retinal identity detection or a clinical gradeability assessment. QC resizes large images to `QC_MAX_DIMENSION` before scoring; the independent classifier evaluation does not measure this web intake gate.
- The file limit is 15 MB; decoded images are limited to `MAX_IMAGE_PIXELS`. JPEG/PNG content is verified rather than trusting MIME headers. These are validation limits, not performance measurements.
- Health-worker lists poll the server every 15 seconds. Status updates appear on the next successful poll. Failed requests display errors.
- Routing uses a user-confirmed geocoded village/place, not the health worker centre. The public Nominatim default is for moderate, explicitly triggered searches only: no autocomplete, a one-request-per-second limit, identifying User-Agent, local caching, visible OpenStreetMap attribution, and a configurable provider URL. Do not send patient names or confidential street addresses to the provider. Production-scale deployments should use a managed or self-hosted geocoder. The all-queues-full fallback chooses the smallest pending queue; the default threshold of 10 is not a hard cap.
- Lesion-aware grading is not active. IDRiD lesion segmentation tooling is optional and no versioned fused grading checkpoint or held-out comparison is installed, so the application does not claim that highlighted lesions calculate the DR grade.
- The 100-patient simulation uses the same routing function but counts only that worker's simulated queue. Simulated cases cannot fill ordinary-case queues. Clearing simulation removes only that worker's simulated cases and associated events. The button remains available after reload.
- “Doctor notified in-app” means the case was placed in the assigned doctor's queue. There is no delivery receipt or external messaging service.
- Consent confirmation and doctor review/referral actions are logged. Older cases without recorded consent show “Not recorded” in reports; no history is backfilled.
- Report downloads rebuild the PDF with current labels. Previously downloaded copies cannot be changed by the app.
- `SECRET_KEY` may be supplied through the environment. If absent, the server generates a random key at startup, invalidating prior sessions on restart. Demo credentials are for local use only; no production deployment or security certification is claimed.
- The separate browser-only studio, capacity calculator, sample evaluation screens, and MATLAB downloads were removed from the application. The old calculation module remains only for its existing unit tests and is not imported by the running app.

## Verification

Use [full verification](docs/QUALITY_GATES.md) for live inference, database and Flutter tests. The commands below cover the web build and focused regression checks. [AUDIT.md](AUDIT.md) records an earlier audit.

```powershell
npm run build
npm test
services/backend/.venv/Scripts/python -m unittest tests/image_qc_test.py tests/model_service_test.py
```

The focused backend tests verify image-quality regressions and ensure the model bridge rejects missing provenance or fabricated explanations. They do not test clinical accuracy.

For the current browser checks, build the app and run `node tests/offline-capture-browser.cjs` with Microsoft Edge installed. The script runs on loopback and uses synthetic intake values. [Browser and accessibility commands](docs/QUALITY_GATES.md#reproduce-the-screening-workflow)

Screening support tool. Not a diagnosis. The doctor makes the final decision.

## ML service and research tooling

New submissions require the private ML service and a compatible trained checkpoint; otherwise the API returns a clear service-unavailable response. Training tools, setup, immutable runs, resume requirements, and limitations are documented in [services/ml/README.md](services/ml/README.md). Current integration verification is recorded in [AUDIT.md](AUDIT.md).

### Bilateral retinal screening

In **Health worker → New screening**, select or capture the patient's right (OD) and left (OS) photos. The camera control requests the rear camera on supported mobile browsers. Use a compatible retinal imaging setup. Choose a single eye and document why the other eye is missing when both cannot be captured.

Verify the sides against the capture record. Filename tokens such as OD, OS, right and left are hints. A conflict requires swapping, replacing or recording a reason. Changing images resets confirmation. Verification depends on the operator. No anatomical laterality classifier is installed. The browser compares preview pixels. The backend checks both submitted photos and originals for duplicates before inference. It compares resized pixels in rotated and mirrored orientations and checks for matching image details under geometric alignment. The checks can miss altered copies or flag unusually similar photos. Verify and retake flagged captures.

The multipart endpoint `POST /api/hw/submit` uses `capture_mode=both|right|left`, `eyes_confirmed=true`, and side-prefixed fields such as `right_photo`, `right_image_variant` and `right_original_photo` (when enhanced). Use `missing_eye_reason` for single-eye capture and `laterality_override` for conflicting filenames. Each file is limited to 15 MB. Allow up to 61 MB at the proxy when sending two originals and two enhanced files. Legacy clients can still send the original unlabelled photo contract. These submissions do not establish laterality.

Each eye passes QC and inference independently. A failed eye returns its side and prevents submission of the pair. Both eyes share one assignment and one review. The case summary uses the highest predicted grade and its associated confidence, with right first on ties. Either eye can trigger priority. Doctor review requires `eye_grades` for exactly the captured sides and a `doctor_grade` matching their maximum. This aggregation is a project workflow choice requiring clinical evaluation. Existing single-image reports remain readable.

Authenticated images and reviewed QR reports support `eye=right` or `eye=left`. Omit the query parameter for the summary image. The combined PDF includes both captured photographs and per-eye grades.

Run `services/backend/.venv/Scripts/python.exe tests/bilateral_test.py` for isolated MongoDB/GridFS tests with mock predictions. After `npm run build`, run `node tests/bilateral-browser.cjs` with Playwright and Edge installed for the mocked intake and review browser test.
