# Netra-Screen patient Android handoff

## Patient usability update (2026-10-15)

The review APK uses a table-style home menu and table presentation for doctor-authored food guidance. Activity remains discoverable even when exercise is not approved; actual exercise actions still require the server's approved feature and activity list. Known approved movements show practical instructions without inventing repetitions, duration, clearance, or step targets. Original doctor wording and safety notices remain available in simpler mode.

The configuration parser now retains the server's doctor-plan section, including step goals and follow-up dates. Previously the empty fallback allowlist accidentally dropped those fields. Display preferences apply immediately, persist per patient on the phone, and queue server sync separately from clinical settings. Authenticated reads share in-flight requests, briefly cache successful responses, and retry transient GET failures once. POST requests are not automatically retried; eligible idempotent observations can remain in the phone's pending queue. Each page has a refresh action, failed primary reads have retry controls, and unvisited pages no longer fetch on login.

Health Connect distinguishes installed/available from permission-granted. From **Records → Steps**, enable the source health app's sharing of Steps with Health Connect, then allow Netra-Screen to read Steps and import today's aggregate. Profile also exposes the system connection settings. A compatible source app/device must supply the data; the app does not fabricate steps or promise compatibility with every phone health app. Manual entries remain available. See [Android's Health Connect setup](https://developer.android.com/health-and-fitness/health-connect/get-started) and [Google's connected-app guidance](https://support.google.com/android/answer/12201227).

Chair-rise assistance checks the current approved configuration before opening the camera. It supports packed NV21 and strided YUV420 camera frames, requires stable seated/standing samples, resets tracking on missing landmarks, pauses in the background, excludes paused time, respects configured session limits, and reuses one idempotency ID on save retries. Video is processed on the device. Counts remain estimates, not a validated form assessment or medical safety clearance. The instructional wording draws on [NHS chair-based movement guidance](https://www.nhs.uk/live-well/exercise/strength-exercises/) and [exercise stop guidance](https://www.cuh.nhs.uk/patient-information/cardiac-rehabilitation-home-exercise-guidelines/); generic exercise doses from those sources are intentionally not copied into patient plans.

### This demo APK: Render or laptop connection

The APK is a **debug-signed review/demo build**, not a store release. It defaults to `https://netrascreen.onrender.com` and includes **Demo server connection** on sign-in and Profile. Changing the server signs out the current session to avoid sending an existing token to another backend. Use the backend origin only, without `/api`.

- For Render: deploy the updated backend yourself, then use its HTTPS origin. The database credentials stay on the backend, never in the APK.
- For a laptop demo: start the backend with its normal database configuration, use the same Wi-Fi on phone and laptop, and enter `http://<laptop-Wi-Fi-IPv4>:5001`. Permit the backend port only on your trusted private network. Do not enter `localhost` on the phone. Local HTTP is for synthetic/demo data only.
- The isolated preview fixture can be run with `PATIENT_DEMO_PORT=5108` and `python tests/patient_demo_server.py`. It uses memory-only synthetic data, binds loopback, and must never be deployed or mistaken for a connection to the real patient database.

Hosted API startup now defaults to reviewed lexical retrieval instead of loading torch/MiniLM/Chroma into a small web instance. `RAG_VECTOR_ENABLED=true` is an explicit opt-in for sufficiently provisioned hosts. `render.yaml` defaults it to false; existing manually configured services may need that environment setting applied in Render. This does not remove the reviewed guidance or doctor approval rules.

Mobile regression coverage includes the table menu, approved exercise explanations, failed-response recovery, authentication expiry, local preference persistence/toggle, doctor-plan parsing, idempotent pending observations, YUV conversion and stable chair-rise counting. Physical-phone Health Connect interoperability and real-person camera accuracy still require device testing; emulator/UI and pure-function tests do not establish those outcomes.

This implementation uses the existing Flask API and MongoDB. A patient sees a case only after its assigned doctor saves a final decision. The AI screening grade and doctor grade remain separate. The UI and assistant never derive exercise clearance, medication doses, glucose targets, or nutrition prescriptions from retinal images.

## Build and install

1. Configure the backend using the variables below and run its normal MongoDB migration/index initialization. Deploy the backend changes before distributing the APK.
2. From `patient_app`, run `flutter pub get`, `flutter analyze`, `flutter test`, and `flutter build apk --debug --dart-define=API_BASE_URL=https://YOUR-BACKEND`. The URL must use HTTPS for production use. The local emulator default is `http://10.0.2.2:5001` in debug mode only.
3. Install the generated `build/app/outputs/flutter-apk/app-debug.apk` with Android's package installer or `adb install -r` on Android 8.0 (API 26) or newer. This APK is debug signed for review. Create and protect a release keystore before distribution.

The configured example backend URL is `https://netrascreen.onrender.com`. It will need the patient API changes deployed before this APK can sign in. The app does not contain database, SMTP, or admin credentials.

## Backend settings

| Variable | Purpose |
| --- | --- |
| `MONGODB_URI`, `MONGODB_DB_NAME`, `SECRET_KEY` | Existing backend database and JWT settings. |
| `SMTP_HOST`, `SMTP_PORT` | Mail server. Port defaults to 587. STARTTLS is used. |
| `SMTP_USER` (or alias `SMTP_USERNAME`), `SMTP_PASSWORD` | Optional SMTP authentication, set only in the server environment. |
| `SMTP_FROM` | Verified sender address. |
| `PUBLIC_APP_URL` | Phone-reachable HTTPS frontend origin. Invitation buttons use `/patient/start` on this origin. |
| `PATIENT_ONBOARDING_URL` | Optional HTTPS override for the deployed `/patient/start` page. |
| `PATIENT_APP_DOWNLOAD_URL` | Optional trusted HTTPS Android download link shown in emails and the setup page. Leave blank until an official build is published; otherwise patients are told to ask their clinic. |

No SMTP configuration means the clinician sees **Delivery not configured** after review. A failed or unconfigured invitation can be retried by the assigned doctor from the case detail. The doctor decision remains saved. The email contains a single-use activation, claim, or password-reset link and no diagnosis or password. Activation links expire in 24 hours; reset and claim links in one hour. Re-reviewing a case does not send another initial invitation.

### Invitation design and first-use guide

Emails include a mobile-friendly HTML card and a complete plain-text alternative. Activation, existing-account screening links, and password reset have separate instructions. `SMTP_USER` and `SMTP_USERNAME` are both supported for authentication (`SMTP_USER` takes precedence; `SMTP_USERNAME` is an alias).

Deploy the frontend and backend together before sending new invitations. The public `/patient/start` page is not a clinician login page. Its button opens the installed Android app through the registered `netrascreen://patient` scheme. A private token travels in the URL fragment, not an HTTP query, and the page removes that fragment from browser history after reading it. No activation or screening-link request happens merely by opening the page, including mail scanners opening it. Do not forward invitation URLs. The browser guide does not check token validity; the app/API enforces expiry and single use.

1. **New patient:** Install the clinic-supplied Android app, open the activation email on the phone, choose Open Netra-Screen, set a password of at least 12 characters, then sign in with the invited email. Manual activation-token entry remains available in the app if the link does not open.
2. **Existing patient:** Sign in first with the invited email, return to the screening-link email on that phone, open Netra-Screen from its guide, then refresh Eye health. No second account is needed.
3. **After sign-in:** Home provides the care overview; Eye health shows reviewed cases and plans; Records stores observations and optional Health Connect step imports; Activity shows doctor-approved activities; Profile includes display and privacy settings.

`GET /api/v1/patient/onboarding` is public and returns only the validated optional download URL, never patient data or tokens. If unavailable, the guide still shows clinic installation instructions. No store listing or download is invented when no official URL is configured. The guide requires no Health Connect permissions to sign in.

## API contract

The clinician intake/review endpoints keep their existing paths. New intake form fields are `patient_email` (optional) and `patient_email_consent` (`true`/`false`). The review body may include `care_plan` with doctor-authored fields: `clinical_findings`, `follow_up_date`, `follow_up_interval`, `referral_instructions`, `activity_clearance` (`none`, `limited`, `approved`), `activity_restrictions`, `approved_activities`, `step_goal`, `glucose_instructions`, `glucose_targets`, `nutrition_guidance`, `precautions`, `prescription`, and `medication_schedule`. The last field requires a prescription. Plan versions retain author and timestamp.

| Route | Access | Purpose |
| --- | --- | --- |
| `POST /api/v1/patient/activate` | Single-use token | Choose password. |
| `POST /api/v1/patient/login` | Public, throttled | Obtain patient JWT after activation. |
| `POST /api/v1/patient/recovery`, `/reset` | Public, throttled | Generic recovery response and single-use reset. |
| `POST /api/v1/patient/claim` | Patient JWT and emailed token | Explicitly link a reviewed case to an existing account. |
| `GET /api/v1/patient/me`, `/cases`, `/summary` | Patient JWT | Own profile, reviewed cases and labelled summary. |
| `GET /api/v1/patient/cases/{id}/image` | Patient JWT | Own retinal image, no-store response. |
| `GET,POST /api/v1/patient/entries/{kind}` | Patient JWT | Own glucose, lab HbA1c, meal, steps, activity, exercise, or note entries. `client_id` makes creates idempotent. |
| `PUT,DELETE /api/v1/patient/entries/{kind}/{id}` | Patient JWT | Correct or remove own optional observations. |
| `GET /api/v1/patient/assistant?q=...` | Patient JWT | Deterministic, source-labelled response. |
| `GET /api/v1/patient/export` | Patient JWT | Explicit JSON export of own cases, plan versions and entries. |
| `POST /api/v1/patient/privacy-requests` | Patient JWT | Record a deletion request for clinic review. |
| `POST /api/v1/doctor/cases/{id}/retry-invitation` | Assigned doctor JWT | Retry failed or unconfigured delivery. |

List endpoints accept `limit` and `offset`. Patient routes use the patient ID from the authenticated user, and an image path checks both that ID and the reviewed status. The public QR report token is never patient authentication. The app stores the JWT, patient ID, and unsynced patient entries in Android secure storage. It does not persist images or video to public storage.

## MongoDB indexes and migration

`init_db` creates indexes for patients, patient email, patient case links, care-plan case/version, single-use token hash and expiry, patient entries with kind/client ID, access audit, invitation case ID, auth attempts, and privacy requests. Run it during deployment after backing up MongoDB. Existing cases remain unlinked; do not bulk-match names or phone numbers. Existing clinician user roles and case IDs are retained. For old cases, use a separate, verified identity workflow before patient linking.

## Privacy and clinical review

The app asks for camera access only when an explicitly approved chair-rise session starts. The camera stream is processed on device by ML Kit; no video is uploaded. Only completed repetition count and duration are submitted. The count is movement feedback, not medical safety clearance. Health Connect step access is requested on demand; manual steps remain available when access is denied or unavailable. Imported counts are stored as one replaceable daily aggregate, separate from manual entries. Patients can revoke Health Connect access in the app.

Patient-created data can be corrected or deleted by the patient. Account/data deletion requests are recorded for clinic review; this implementation does not automatically erase clinical screening cases because a clinical retention policy has not been provided. Set an institution-approved retention and fulfillment process before release. Clinician-authored text and safety messages require clinical review before deployment. [CDC guidance](https://www.cdc.gov/diabetes/diabetes-testing/index.html) distinguishes a laboratory A1C test from a point-in-time blood sugar test; the app records them separately.

The glucose alert thresholds in the review build follow [CDC low blood sugar guidance](https://www.cdc.gov/diabetes/treatment/index.html) and [CDC urgent DKA guidance](https://www.cdc.gov/diabetes/about/diabetic-ketoacidosis.html). They do not diagnose, adjust medication, or replace a personal emergency plan. Clinical governance must approve this wording before release.

## Current limitations requiring further work

- The APK is a review build. No live MongoDB/SMTP delivery or physical Android camera/Health Connect run was performed in this workspace.
- Meal photos/nutrient estimates and localized Hindi strings are not implemented yet. The UI does not claim those functions exist. Glucose, lab HbA1c, and step trends show only recorded values; exercise sessions have a dated history. Patient-created entries that fail on network transport are queued in Android secure storage with their original idempotency ID, shown as unsynced, and retryable. Local reminders are patient selected and require device permission; actual delivery needs physical-device verification.
- The camera counting thresholds are a prototype and have not been clinically validated. Test device orientation, full-body visibility, and permissions on physical Android devices before relying on it.
- Deletion requests need a clinic operator workflow and retention policy. The export is available through the authenticated API and an explicit in-app view/copy action.

## Verified walkthrough

The isolated handoff test inserts a pending case (because retinal inference requires a running model), checks that no invitation exists, then calls the real Flask doctor review endpoint with a final grade and plan. A mail test double captures the invitation token. The test activates the patient, confirms the token cannot be reused, signs in, reads only that patient's reviewed case and plan, writes an idempotent glucose entry, rejects an unapproved exercise session, updates the doctor plan to approve chair stands, and records a session. It also checks daily Health Connect aggregate replacement, failed mail retry, authenticated export, and recovery token single use. These use the real Flask route and validation code with `mongomock`; they do not contact Atlas, SMTP, an Android device, or the ML service. The existing web build and JavaScript tests were run separately.

Install the test-only dependency from `tests/patient_requirements.txt` in a development environment before running `python tests/patient_handoff_test.py`.
