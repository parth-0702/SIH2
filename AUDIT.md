# Integration verification — 2026-09-29

This records checks performed during the approved integration. It does not reconstruct a
missing historical audit and is not clinical validation or a production certification.

## Preserved application

SHA-256 comparison against the pre-integration snapshot verified 46 protected files unchanged:
frontend source/assets, Flask backend (including the local database), frontend package files,
Vite/TypeScript configuration and existing ML runtime requirements. The current placeholder,
authentication/roles, ownership, consent, upload acceptance, urgency, routing, PDFs and
simulation remain authoritative. No database migration, frontend dependency change, public
ML route or trained-model activation was introduced.

Recovery snapshot: tmp/recovery-20260929-185333/workspace.zip, with manifest.json, Git status
and HEAD record alongside it. All 62 archived files were verified by SHA-256. It includes
source and local application data and the supplied ZIP, but excludes .git, installed runtimes,
node_modules, dist, tmp and Python caches. Treat this local recovery artifact as private.
It was not committed. Prior uncommitted changes and deliberate deletions were retained.

## Executed checks

- `npm test`: 8 domain tests passed.
- `npm run build`: TypeScript and Vite production build passed, 82 modules transformed.
- `services/backend/.venv/Scripts/python tests/backend_audit.py`: 7 tests passed, exercising
  role login, auth/ownership, uploads/QC, actual SQLite routing, review/referral, PDF creation,
  simulation isolation and repeatable placeholder output with isolated test data.
- Existing `tests/browser_audit.cjs`: passed in headless Microsoft Edge with isolated servers
  and database. Covered landing, role guards, consent, invalid upload, submission, protected
  images, PDF downloads, review, referral, polling, simulation, reload/clear, mobile and logout.
- `python -m unittest discover -s tests -p "*_test.py" -v`: 25 research tests passed, including
  dataset layouts and invalid data, cross-split duplicate bytes, membership/configuration
  mismatches, hashing, finite/shape/probability checks, immutable outputs, missing optional
  models, enhancement isolation and Grad-CAM hook cleanup. A tiny synthetic model exercised
  actual optimizer steps and resume equivalence; EfficientNet-B4 random initialization
  exercised architecture, transforms and Grad-CAM. A synthetic segmentation run also tested
  training/export, missing annotation rejection and overwrite protection. These are not trained-model results.
- `python tests/ml_contract.py`: passed health, MIME/corrupt upload rejection and missing-model
  503 contract for the existing optional local bridge.
- Python AST parsing: 29 application/research/test source files passed (environments excluded).
- Optional downloader installed in an isolated project environment; `pip check` passed and
  `kagglehub.competition_download` imported successfully. Exact resolution recorded in
  services/ml/requirements-download.lock. No dataset download or authentication was attempted.
- Status CLI reported APTOS, classifier, vessel and lesion assets MISSING. Structure training
  and dataset-download entrypoints refused to run without their explicit opt-in flags.

ML tests used local Python 3.14, torch 2.10.0+cpu and torchvision 0.25.0+cpu. No trained assets
were required. Windows sandbox restrictions initially blocked Vite child processes and Python
temporary-directory access; the same checks passed with normal process/filesystem access.

## Warnings and limits

Existing Vite configuration reports an empty React chunk and the Three.js chunk above 500 kB.
The existing backend audit reports unclosed test-response ResourceWarnings; all assertions
passed. The installed FastAPI/Starlette TestClient emits an httpx deprecation warning.
TorchScript trace/load emits Python 3.14 deprecation warnings; synthetic export/loading passed,
but a supported Python runtime should be used for future structure-training work.
None of these warnings was hidden or treated as a clinical/functional success criterion.

No real dataset training, clinical accuracy, segmentation quality, patient independence,
calibration, production load or deployment was verified. Exact-byte duplicate detection does
not detect transformed/re-encoded copies. Supplied IDs/labels are not independently verified.
Structure training is optional and its actual dataset runs remain unverified. TorchScript
artifacts must come from trusted sources. Model hashes establish bytes only, not provenance.
Historical performance statements and trained-asset claims from the ZIP were not adopted.

## Scope of changes

Selected dataset, training, evaluation, inference and optional anatomy/quality tools were
adapted under services/ml, with research tests and documentation. The old browser studio,
MATLAB downloads, browser-only role switching, historical audit claims and exploratory
threshold-tuning scripts were excluded. The existing Flask API has no ML adapter because
trained inference is intentionally not connected. Future activation requires compatible
weights, documented preprocessing, independently reproducible evaluation, a protected
backend adapter, additive provenance design and corresponding dashboard/PDF tests.
