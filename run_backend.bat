@echo off
setlocal
REM ============================================================
REM  HTTT01 - Run the FastAPI backend server
REM    - Ensures .venv exists (creates + installs if missing)
REM    - Initializes DB (SQLite) or runs Alembic (Postgres)
REM    - Seeds demo data
REM    - Starts uvicorn on http://localhost:8000
REM  Usage: double-click from this folder, or run:
REM    D:\z_current\PTUDHDT\final\htTT01\run_backend.bat
REM ============================================================

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"

cd /d "%BACKEND%" || (
    echo [ERROR] backend directory not found: %BACKEND%
    goto :end
)

REM ---- 1) Ensure virtual env exists -------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [setup] Creating virtual environment at %BACKEND%\.venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create venv. Make sure Python 3.10+ is on PATH.
        goto :end
    )
)
set "PY=.venv\Scripts\python.exe"

REM ---- 2) Ensure requirements are installed ----------------------------
"%PY%" -c "import fastapi, uvicorn, alembic, sqlalchemy, pydantic_settings, argon2"
if errorlevel 1 (
    echo [setup] Installing requirements ...
    "%PY%" -m pip install --upgrade pip
    "%PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] pip install failed. See output above.
        goto :end
    )
)

REM ---- 3) Load optional .env (pydantic-settings handles .env/.env.example)
REM    Default DATABASE_URL is sqlite:///./httt01.db - no Postgres needed.
if not exist ".env" if exist "..\.env.example" (
    echo [setup] No .env found; copying .env.example -^> backend\.env
    copy "..\.env.example" ".env" >nul
)
REM Make pydantic pick up a root-level .env if one exists.
if exist "..\.env" set "ENV_FILE=..\.env"

REM ---- 4) Initialize schema + seed (idempotent) ------------------------
echo [init] Running scripts\bootstrap.py (create schema + seed demo data) ...
"%PY%" -m scripts.bootstrap
if errorlevel 1 (
    echo [ERROR] bootstrap failed. See output above.
    goto :end
)

REM ---- 5) Start the server ---------------------------------------------
set "PORT=8000"
if not "%HTTT01_PORT%"=="" set "PORT=%HTTT01_PORT%"

echo.
echo ============================================================
echo  HTTT01 backend starting on http://localhost:%PORT%
echo    API docs : http://localhost:%PORT%/docs
echo    Health   : http://localhost:%PORT%/healthz
echo  Press Ctrl+C to stop.
echo ============================================================
echo.

"%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port %PORT% --reload

:end
if errorlevel 1 pause
endlocal
