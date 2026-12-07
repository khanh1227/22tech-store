@echo off
setlocal
REM ============================================================
REM  HTTT01 - Run the React + Vite frontend dev server
REM    - Runs npm install if node_modules is missing
REM    - Starts vite on http://localhost:5173
REM  Usage: double-click from this folder, or run:
REM    D:\z_current\PTUDHDT\final\htTT01\run_frontend.bat
REM ============================================================

set "ROOT=%~dp0"
set "FRONTEND=%ROOT%frontend"

cd /d "%FRONTEND%" || (
    echo [ERROR] frontend directory not found: %FRONTEND%
    goto :end
)

REM Check node/npm
where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js not found on PATH. Install Node 18+ from https://nodejs.org
    pause
    goto :end
)

REM Install deps if needed
if not exist "node_modules" (
    echo [setup] Running npm install ...
    call npm install
    if errorlevel 1 (
        echo [ERROR] npm install failed.
        pause
        goto :end
    )
)

set "PORT=5173"
if not "%HTTT01_FE_PORT%"=="" set "PORT=%HTTT01_FE_PORT%"

echo.
echo ============================================================
echo  HTTT01 frontend dev server on http://localhost:%PORT%
echo  Press Ctrl+C to stop.
echo ============================================================
echo.

call npm run dev -- --port %PORT%

:end
if errorlevel 1 pause
endlocal
