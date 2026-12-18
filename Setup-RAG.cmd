@echo off
setlocal
cd /d "%~dp0"
set "V=services\backend\.rag\.venv"
set "PY=%V%\Scripts\python.exe"
where uv >nul 2>&1 || (echo Install uv before running this setup. & exit /b 1)
if not exist "%PY%" (
    uv venv --python 3.12 "%V%" || exit /b 1
)
"%PY%" -c "import sys; assert sys.version_info[:2] == (3,12)" || exit /b 1
uv pip install --python "%PY%" -r services\backend\requirements.txt || exit /b 1
uv pip check --python "%PY%" || exit /b 1
set "PYTHONPATH=services\backend;tests"
"%PY%" -m unittest care_rag_provider_test clinical_rag_test guideline_references_test || exit /b 1
"%PY%" -c "from rag_indexer import build_index,query_index,load_passages; _,store,_,v=build_index(); assert store.count()==len(load_passages()); assert query_index('diabetes retinal safety',3); print('Vector retrieval OK',store.count(),v)" || exit /b 1
echo ready>"%V%\ready.flag"
echo Backend ready. Restart npm run backend to use Python 3.12.
