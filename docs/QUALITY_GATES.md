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

The CPU script reports first-request and warmed timings separately for the real inference endpoint. It includes image decode, quality checks, calibrated grading and the Grad-CAM overlay. The JSON is written to `tmp/phase2-cpu-benchmark.json`. It exits unsuccessfully if any warmed sample reaches 3 seconds.

Run `npm run build` and then `node tests/offline-capture-browser.cjs` for the 360 px capture and offline workflow. It uses installed Microsoft Edge by default. To add the axe audit, make `axe-core` resolvable and set `NETRA_CHECK_AXE=1`. For the Lighthouse snapshot, install `lighthouse` and `puppeteer-core` alongside it, set `NETRA_TEST_BROWSER=chrome` and set `NETRA_LIGHTHOUSE_PORT` to an unused loopback port such as 9337. Use `NODE_PATH` if the tools are installed outside the project dependencies. The test requires at least 90/100 and writes `tmp/phase2-lighthouse.json`. The speech check verifies the text and locale sent to the browser. An installed device voice is needed for audible playback.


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
