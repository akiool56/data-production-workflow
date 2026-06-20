@echo off
cd /d "%~dp0"
echo ========================================
echo   EvidenceFlow Studio - Quick Start
echo ========================================
echo.
set API_DIR=%~dp0evidenceflow-studio\apps\api
set WEB_DIR=%~dp0evidenceflow-studio\apps\web
echo [1/2] Starting Backend (FastAPI :8000) ...
start "EF-Studio-Backend" cmd /c "cd /d %API_DIR% && echo [Backend] uvicorn app.main:app ... && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
echo [2/2] Starting Frontend (Next.js :3000) ...
start "EF-Studio-Frontend" cmd /c "cd /d %WEB_DIR% && echo [Frontend] npm run dev ... && npm run dev"
echo.
echo Starting up...
echo.
echo ========================================
echo   EvidenceFlow Studio
echo.
echo   Frontend : http://localhost:3000
echo   Backend  : http://localhost:8000
echo   API Docs : http://localhost:8000/docs
echo.
echo   Browser will open in 5 seconds...
echo ========================================
echo.
timeout /t 5 /nobreak >nul
start http://localhost:3000
echo Browser opened. Please wait for the frontend to load.
echo.
echo Close the console windows to stop services.
echo.
pause
