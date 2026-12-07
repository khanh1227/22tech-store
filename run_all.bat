@echo off
setlocal
REM ============================================================
REM  HTTT01 - Run Backend + Frontend
REM ============================================================

set "ROOT=%~dp0"

echo [HTTT01] Starting backend ...
start "HTTT01 Backend" cmd /k ""%ROOT%run_backend.bat""

echo [HTTT01] Starting frontend ...
start "HTTT01 Frontend" cmd /k ""%ROOT%run_frontend.bat""

echo.
echo ============================================================
echo  HTTT01 launched.
echo    Backend  : http://localhost:8000/docs
echo    Frontend : http://localhost:5173
echo  Two new windows opened. Close them to stop each service.
echo  Press any key in THIS window to close it.
echo ============================================================
echo.
pause
