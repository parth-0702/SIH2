# Full validation

## Reproduce the screening workflow

From the repository root, install the combined test dependencies once in the backend environment. The runner uses this environment for both Python services. With MongoDB Server on PATH, run the following in PowerShell.

```powershell
services/backend/.venv/Scripts/python -m pip install -r tests/patient_requirements.txt
services/backend/.venv/Scripts/python scripts/verify.py --coverage
services/backend/.venv/Scripts/python tests/ml_contract.py
services/backend/.venv/Scripts/python scripts/benchmark_cpu.py
```

On Linux use an activated virtual environment and replace the interpreter path with `python`. Pass `--mongod "path/to/mongod.exe"` for a nonstandard install or `--mongo-port 27029` for an existing dedicated loopback test server. The default creates a temporary data directory and starts its own MongoDB process. Both modes start CPU inference on a free loopback port, exercise Flask through its test client and remove the unique test database during cleanup. No demo seed, API keys or hosted database are needed.

The runner exits unsuccessfully on errors, failures, skips or fewer than six successful live integration checks. With `--coverage` it also requires 60% branch-aware coverage across `services/backend`. [The workflow](../.github/workflows/verify.yml) uploads `tmp/verification.json` and `tmp/backend-coverage.json`. The separate ML contract, web and Flutter jobs report their own results.

The CPU script reports FastAPI lifespan startup, the first request after startup and warmed timings separately for the real inference endpoint. It includes image decode, quality checks, calibrated grading and the Grad-CAM overlay. The JSON is written to `tmp/phase2-cpu-benchmark.json`. It exits unsuccessfully if the first request or any warmed sample reaches 3 seconds. Model loading runs during service startup.

### Timed doctor queue and photo walkthrough

Run with Node.js, a built frontend using the relative API path, and an installed Chromium browser. The following commands select Chrome. The default is Edge.

```powershell
npm run build
$env:NETRA_TEST_BROWSER = 'chrome'
services/backend/.venv/Scripts/python scripts/verify.py --coverage --browser
```

The [doctor browser test](../tests/walkthrough-browser.cjs) starts timing before a real multipart upload, waits for automatic dashboard refresh and fails at 60 seconds. It records a synthetic microphone, renders a colour card with a marked mouth region, checks pause, seek and speed changes, saves to GridFS and replays the result. The test writes `tmp/doctor-browser.json`. A [separate frame test](../tests/walkthrough_api_test.py) checks opening and closure during tone and silence. Both tests run without a D-ID request or real personal details.

Run `npm run build` and then `node tests/offline-capture-browser.cjs` for the 360 px capture and offline workflow. It uses installed Microsoft Edge by default. To add the axe audit, make `axe-core` resolvable and set `NETRA_CHECK_AXE=1`. For the Lighthouse snapshot, install `lighthouse` and `puppeteer-core` alongside it, set `NETRA_TEST_BROWSER=chrome` and set `NETRA_LIGHTHOUSE_PORT` to an unused loopback port such as 9337. Use `NODE_PATH` if the tools are installed outside the project dependencies. The test requires at least 90/100 and writes `tmp/phase2-lighthouse.json`. The speech check verifies utterance text and locale, then simulates a device without voices. It decodes all 27 cached files, checks for non-silent samples and waits for audio playback to advance on both quality warnings and urgent results in all three languages. The committed audio is generated from fixed UI text with eSpeak NG. To rebuild it after translation changes, install `espeakng-loader` and FFmpeg, then run `python scripts/generate_alerts.py` and rebuild the web app.

The `--browser` runner also executes [the report browser test](../tests/report-browser.cjs) with a simulated API. The server-side checks in [the access matrix](../tests/public_report_pending_test.py) and [MongoDB integration suite](../tests/mongo_integration_test.py) separately check access denial and permitted reads.

### Android verification

Use a disposable Android emulator or a test phone without patient data. Check total memory with `adb shell cat /proc/meminfo`. For a local web demo, run `adb reverse tcp:5174 tcp:5174` and `adb reverse tcp:5001 tcp:5001`. Open `http://127.0.0.1:5174/health-worker`, sign in, select **New Screening**, and choose a single eye. Enter synthetic details. Try a dark PNG, play the warnings in each language and replace the image with `docs/audit-assets/non_referable-original.png`. Verify the successful quality check and that the screen fits. The recorded Android run used a 2 GB emulator, a 360 px WebView and simulated account responses.

For the scheduling probe, run the following inside `patient_app` on a fresh test emulator. Grant notification permission if prompted. This entry point schedules and clears only the test follow-up IDs. It shares the normal app ID, so use a disposable installation.

```powershell
flutter run -t tool/verify_reminders.dart
```

Expect `NETRA_REMINDERS_PASS Android queued [100, 101] and cleared both` in the Flutter log. Restart with `flutter run -t lib/main.dart` for the normal patient app. This checks scheduling and cancellation without waiting for a future delivery.

### First launch

Use the web, API and ML addresses printed by the launcher for all checks and emulator port mappings. The examples use the default ports. If one is occupied, the launcher selects an available port for that service.

On Windows with Git, Node.js 24, uv and a running local MongoDB service, use a fresh project copy with no `node_modules`, `.team`, `.netra` or environment files. Run `Team-Demo.cmd` once. The test used a dedicated database server on a loopback port selected by `NETRA_DEMO_MONGO_PORT` (default 27017). Wait for all three services and verify the web root, `/healthz` on port 5001 and `/health` on port 5002. Sign in separately as worker, doctor and admin using [local credentials](../README.md#demo-credentials). Verify that the web server denies requests for `.netra/.env` and `.netra/patient-data.key`.


## Individual suites

Run from the repository root using the backend virtual environment. `tests/patient_requirements.txt` includes API, test-only Mongo mocks, and ML dependencies, because full unittest discovery covers all three areas. Use an installed Flutter SDK matching `patient_app/pubspec.yaml`.

```powershell
.\services\backend\.venv\Scripts\python.exe -m pip install -r tests/patient_requirements.txt
npm test
npm run build
.\services\backend\.venv\Scripts\python.exe -m unittest discover -s tests -p "*_test.py"
Push-Location patient_app
flutter analyze
flutter test
Pop-Location
```

## Run the real database checks, not only the isolated contracts

Without a test Mongo URI, six real integration checks are explicitly skipped. To exercise every discovered test, run a dedicated local MongoDB instance bound to loopback (for example port 27029) and the private ML service with the bundled compatible checkpoint. Set the following in the test process before invoking unittest discovery:

```powershell
$env:TEST_MONGODB_URI = 'mongodb://127.0.0.1:27029/?directConnection=true'
$env:ML_SERVICE_URL = 'http://127.0.0.1:5002'
$env:ENVIRONMENT = 'development'
$env:RAG_ENABLED = 'false'
$env:NOTIFICATIONS_ENABLED = 'false'
$env:SMTP_HOST = ''
$env:SENDGRID_API_KEY = ''
$env:GEMINI_API_KEY = ''
$env:PYTHONIOENCODING = 'utf-8'
.\services\backend\.venv\Scripts\python.exe -m unittest discover -s tests -p "*_test.py"
```

The real integration class creates a unique `netrascreen_test_<random>` database, routes the API to that test database only, and drops only that unique database in class cleanup. It uses the explicit test URI rather than the backend's cached client. It never changes production connection configuration. Do not use an Atlas production URI; use an isolated local instance. It performs actual GridFS writes, authenticated image/PDF reads, profile/routing updates, and real ML-service predictions against the de-identified fixture. These engineering tests do not establish clinical accuracy.

The browser checks `tests/clinical-rag-browser.cjs` and `tests/patient-onboarding-browser.cjs` additionally verify desktop/mobile behavior. They use Playwright with Microsoft Edge and synthetic data, start only loopback servers, send no real email, and close their test child processes. Make Playwright resolvable with `NODE_PATH` and build the frontend first.

Generated PDFs/screenshots, downloaded database runtimes and test database files belong under ignored `tmp/` or `test-results/`, never in commits. Original educational reference PDFs are intentionally versioned under `services/backend/guidelines/reference_pdfs/` with source attribution and checksums. Secrets belong only in ignored environment files or the host environment.
