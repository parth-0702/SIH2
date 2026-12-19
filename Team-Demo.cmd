@echo off
setlocal
cd /d "%~dp0"
set "PY=.team\.venv\Scripts\python.exe"
if not defined NETRA_DEMO_MONGO_PORT set "NETRA_DEMO_MONGO_PORT=27017"
set "MONGODB_URI=mongodb://127.0.0.1:%NETRA_DEMO_MONGO_PORT%/?directConnection=true"
set "MONGODB_DB_NAME=netrascreen_team_demo"
set "PYTHON_DOTENV_DISABLED=1"
set "ENVIRONMENT=development"
set "LOG_LEVEL=INFO"
set "HOST=127.0.0.1"
set "PORT=5001"
set "NETRA_LOCAL_DEMO_AUTOFILL=1"
set "NETRA_WAIT_FOR_API=1"
set "VITE_API_TARGET=http://127.0.0.1:5001"
set "VITE_API_BASE_URL=http://127.0.0.1:5001"
set "CORS_ORIGINS=http://127.0.0.1:5174,http://localhost:5174"
set "PUBLIC_APP_URL=http://127.0.0.1:5174"
set "ML_SERVICE_URL=http://127.0.0.1:5002"
set "MODEL_PATH=services/ml/models/robust_efficientnet_b4_dr.pth"
set "ML_DEVICE=cpu"
set "NOTIFICATIONS_ENABLED=false"
set "SMTP_HOST="
set "SENDGRID_API_KEY="
set "RAG_VECTOR_ENABLED=false"
if /i "%~1"=="setup" goto setup
if not exist "%PY%" goto setup
if not exist ".team\.venv\ready.flag" goto setup
if not exist "node_modules\.bin\concurrently.cmd" goto setup
goto start

:setup
where uv >nul 2>&1 || (echo Install uv and rerun Team-Demo.cmd. & exit /b 1)
call npm.cmd ci --no-audit --no-fund || exit /b 1
if not exist "%PY%" (
    uv venv --python 3.12 .team\.venv || exit /b 1
)
uv pip install --python "%PY%" --torch-backend cpu -r services\ml\requirements.txt -r services\backend\requirements.txt || exit /b 1
uv pip check --python "%PY%" || exit /b 1
echo ready>".team\.venv\ready.flag"

:start
"%PY%" services\backend\private_records.py --init-local || exit /b 1
"%PY%" -c "import pymongo, os; pymongo.MongoClient(os.environ['MONGODB_URI'],serverSelectionTimeoutMS=3000).admin.command('ping')" || (echo Start local MongoDB on port %NETRA_DEMO_MONGO_PORT% and try again. & exit /b 1)
"%PY%" services\backend\seed.py || exit /b 1
echo Open http://127.0.0.1:5174 after all three services start.
call node_modules\.bin\concurrently.cmd --kill-others --names ML,API,Web "%PY% -m uvicorn --app-dir services/ml app:app --host 127.0.0.1 --port 5002" "%PY% services/backend/app.py" "node_modules\.bin\vite.cmd --host 127.0.0.1 --port 5174"
