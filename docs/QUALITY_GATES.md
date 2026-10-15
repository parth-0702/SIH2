# Full validation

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
