# Netra-Screen Deployment Guide

This document details the production deployment architecture, step-by-step setup, configuration parameters, migration workflows, and operational procedures for Netra-Screen:

- **Frontend**: React 19 + TypeScript + Vite deployed on **Vercel**
- **Backend**: Python 3.11+ / Flask WSGI (Gunicorn) deployed on **Render**
- **Database**: **MongoDB Atlas** for relational clinical documents (`users`, `cases`, `case_events`)
- **Blob Storage**: **MongoDB GridFS** for durable retinal images and generated heatmaps

---

## 1. System Architecture & Component Interaction

```
[ Browser Client ]
        │
        │ 1. HTTPS / SPA Routing
        ▼
[ Vercel (Frontend CDN) ] ────────── (VITE_API_BASE_URL) ──────────┐
  - React/Vite SPA                                                 │
  - vercel.json rewrites                                           │
  - Authenticated Bearer requests                                  │
                                                                   ▼
                                                       [ Render (Backend Web Service) ]
                                                         - Gunicorn WSGI Server (0.0.0.0:$PORT)
                                                         - Flask API & JWT Auth
                                                         - OpenCV Quality Checks
                                                         - DR Model Inference Point
                                                         - ReportLab In-Memory PDF
                                                                   │
                                                   ┌───────────────┴───────────────┐
                                                   │ MONGODB_URI (TLS Encrypted)   │
                                                   ▼                               ▼
                                        [ MongoDB Atlas Collections ]     [ MongoDB GridFS ]
                                          - users                           - fs.files (retinal photos)
                                          - cases                           - fs.chunks (heatmaps)
                                          - case_events
```

---

## 2. Prerequisites & Resource Setup

### A. MongoDB Atlas Database Setup
1. Log in to [MongoDB Cloud](https://cloud.mongodb.com/).
2. Create or select a cluster (M0 Free Tier or M10+).
3. **Database Access**:
   - Create a database user (e.g. `netrascreen_app`).
   - Assign built-in role: **Read and write to any database** (or scope to `netrascreen`).
   - Choose **Password** authentication and record the secure password.
4. **Network Access**:
   - Add an IP Access entry.
   - For Render (which uses dynamic outbound IP pools on Free/Starter tiers), configure `0.0.0.0/0` (Allow Access from Anywhere).
   - Require strong database user credentials and TLS.
5. **Get Connection String**:
   - Under **Clusters** -> **Connect** -> **Drivers** (Python 3.11+).
   - Copy connection string:
     `mongodb+srv://<username>:<password>@cluster0.abcde.mongodb.net/?retryWrites=true&w=majority`
   - Replace `<username>` and `<password>` with your created database user credentials.

---

## 3. Render Backend Deployment

### Option A: Via Render Blueprint (`render.yaml`)
1. In the Render Dashboard, select **New** -> **Blueprint**.
2. Connect your Git repository.
3. Render reads `render.yaml` automatically.
4. Supply the sync environment variables when prompted (`MONGODB_URI` and `CORS_ORIGINS`).

### Option B: Manual Web Service Setup
1. In the Render Dashboard, select **New** -> **Web Service**.
2. Connect your Git repository (`parth-0702/SIH2`).
3. Set the following fields:
   - **Name**: `netrascreen-api`
   - **Region**: Oregon (or your preferred region)
   - **Branch**: `main`
   - **Root Directory**: Leave blank (uses repo root)
   - **Runtime**: `Python`
   - **Build Command**:
     ```bash
     pip install -r services/backend/requirements.txt
     ```
   - **Start Command**:
     ```bash
     gunicorn --chdir services/backend app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
     ```
   - **Plan**: Free or Starter
4. **Health Check Path**: `/healthz`
5. **Environment Variables**:

| Variable | Recommended Value / Description | Required |
|---|---|---|
| `MONGODB_URI` | `mongodb+srv://<user>:<pwd>@<cluster>.mongodb.net/?retryWrites=true&w=majority` | **Yes** |
| `MONGODB_DB_NAME` | `netrascreen` | No (default: netrascreen) |
| `SECRET_KEY` | 64-char hex string (e.g. `python -c "import secrets; print(secrets.token_hex(32))"`) | **Yes** |
| `PATIENT_DATA_KEY` | Dedicated stable secret from `python -c "import secrets; print(secrets.token_urlsafe(32))"`. See the [patient data migration](docs/PATIENT_DATA_STORAGE.md#deploy-and-migrate) for existing databases. | **Yes** |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app,http://localhost:5173` | **Yes** |
| `ENVIRONMENT` | `production` | **Yes** |
| `ALLOW_DEMO_MUTATIONS` | `false` (set `true` only for competitions/demos) | No (default: false) |
| `JWT_EXPIRY_HOURS` | `12` | No (default: 12) |
| `PYTHON_VERSION` | `3.11.8` | No |

---

### Patient activation emails

Set `SENDGRID_API_KEY` with Mail Send permission and `SENDGRID_FROM` to a
verified sender on the Render instance used by the release APK
(`https://netrascreen.onrender.com` for the current APK). The backend uses
SendGrid over HTTPS. Keep the API key in Render's environment settings.
Set `PUBLIC_APP_URL` to the deployed Vercel origin and
`PATIENT_APP_DOWNLOAD_URL` to the trusted HTTPS distribution URL for the
release APK when available.

The doctor's final review sends the invitation if the patient supplied an
email and consented. The patient can open the link on mobile data or Wi-Fi,
activate their account, and sign in with the invited address. The doctor
and patient can use different networks. Email delivery, first-time
activation, and retrieving the reviewed screening require connectivity.

Verify with a consented test case and a synthetic record on the same hosted
backend. Save the review, check the invitation status, and open the email on a
phone using mobile data. Set a password, sign in, and open Eye Health. Use
**Retry invitation** after fixing a transport failure, or **Replace expired
invitation** if the existing link has expired.

## 4. Vercel Frontend Deployment

1. Log in to [Vercel](https://vercel.com/) and click **Add New** -> **Project**.
2. Import your Git repository (`parth-0702/SIH2`).
3. Set project settings:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `./`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
4. **Environment Variables**:

| Variable | Value | Description |
|---|---|---|
| `VITE_API_BASE_URL` | `https://netrascreen.onrender.com` | Use the same hosted backend as the Android release APK (no trailing slash). |
| `VITE_ENABLE_DEMO_AUTOFILL` | `false` | Set to `true` only if you wish to display demo autofill buttons on login. |
| `VITE_COMPETITION_MODE` | `false` | Enables demonstration/competition mode features. |

5. Click **Deploy**. Vercel will build the frontend and serve it with the configuration defined in `vercel.json` (SPA routing enabled for all role URLs).

---

## 5. Safe SQLite to MongoDB Migration

If you have existing cases or accounts in the local SQLite database (`services/backend/netra.db`) and local images in `services/backend/uploads/`:

> [!IMPORTANT]
> The migration script is strictly non-destructive. It does not delete, alter, or overwrite the source SQLite database.

### Step 1: Dry-Run Validation
Verify records, relationships, and image files without modifying MongoDB:
```bash
python services/backend/migrate_sqlite_to_mongo.py --dry-run --mongo-uri "YOUR_MONGODB_URI"
```

Expected output:
- Counts of users, cases, and case events found in SQLite.
- Count of image files matched in `uploads/` and `uploads/heatmaps/`.
- Confirmation that no writes occurred.

### Step 2: Live Migration
When authorized to execute the migration:
```bash
python services/backend/migrate_sqlite_to_mongo.py --mongo-uri "YOUR_MONGODB_URI"
```

This will:
1. Upsert users into the `users` collection, keeping existing integer `id` values and bcrypt password hashes.
2. Store each retinal photo and heatmap in MongoDB GridFS with associated metadata.
3. Upsert cases into the `cases` collection, linking GridFS file IDs.
4. Upsert case events into `case_events`.
5. Ensure all database indexes are built.

---

## 6. Account Bootstrapping (Without Migration)

If starting with a clean MongoDB database without migrating old data:

### Option A: Seed Standard Demonstration Accounts
```bash
python services/backend/bootstrap.py --seed-demo
```
Creates:
- Health Workers: `priya.hw`, `ravi.hw`, `meena.hw`
- Doctors: `arjun.doc`, `sunita.doc`, `irfan.doc`, `kavitha.doc`

### Option B: Create Custom Production Doctor / Health Worker
```bash
python services/backend/bootstrap.py --create-user \
    --username "dr.patel" \
    --password "SecurePassword123!" \
    --role "doctor" \
    --name "Dr. Sunita Patel" \
    --place "Telangana Eye Center" \
    --city "Hyderabad" \
    --region "Telangana" \
    --specialty "Vitreoretinal Specialist" \
    --contact-phone "+91 9876543210" \
    --lat 17.3850 \
    --lon 78.4867
```

---

## 7. Verification & Smoke Checks

After deployment, perform these verification checks in order:

1. **Liveness Check**:
   ```bash
   curl -i https://netrascreen-api.onrender.com/healthz
   # Expected: HTTP 200 {"status": "ok", "service": "netrascreen-backend", ...}
   ```
2. **Readiness Check (MongoDB connectivity)**:
   ```bash
   curl -i https://netrascreen-api.onrender.com/readyz
   # Expected: HTTP 200 {"status": "ready", "database": "connected"}
   ```
3. **CORS Preflight Check**:
   ```bash
   curl -i -X OPTIONS https://netrascreen-api.onrender.com/api/login \
     -H "Origin: https://your-netrascreen-app.vercel.app" \
     -H "Access-Control-Request-Method: POST" \
     -H "Access-Control-Request-Headers: Content-Type, Authorization"
   # Expected: HTTP 200 with Access-Control-Allow-Origin matching your Vercel URL
   ```
4. **Authentication & Session**:
   - Navigate to `https://your-netrascreen-app.vercel.app/login`.
   - Log in with valid credentials.
   - Verify redirection to `/health-worker` or `/doctor`.
5. **Screening & Image Persistence**:
   - In Health Worker workspace, submit a valid screening photo.
   - Verify quality check passes and case is assigned to the nearest doctor.
   - Check modal opens with both submitted photo and illustrative heatmap.
   - Click **Download PDF Report**; verify clean PDF generation.
6. **Doctor Review & Full-Page Viewer**:
   - Log in as the assigned doctor.
   - Verify case appears in queue with urgency tags and patient location.
   - Open case detail and navigate to full-page retinal inspection:
     `/doctor/cases/:caseId/retina`.
   - Test zoom controls (+ / - / Fit image).
   - Submit clinical review or referral note. Verify status updates immediately.
7. **Cold Restart Persistence**:
   - Restart the Render web service in Render dashboard.
   - Re-open the doctor workspace after restart; verify all cases and images remain accessible without loss.

---

## 8. Rollback & Backup Procedures

### Database Backups (Atlas)
- Continuous cloud backup is provided by MongoDB Atlas (under **Backup** tab).
- Before running live migrations or schema adjustments, take an on-demand snapshot in the Atlas console.

### Frontend Rollback (Vercel)
- Go to **Deployments** in your Vercel project.
- Locate the previous stable deployment.
- Click the three-dots menu -> **Instant Rollback**.

### Backend Rollback (Render)
- Go to the **Deploys** tab on Render.
- Select the prior successful build.
- Click **Rollback to this deploy**.
