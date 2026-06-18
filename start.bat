@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo   Video Workbench Quick Start
echo ========================================
echo.
echo Root: %CD%
echo Frontend: http://127.0.0.1:5173
echo Backend:  http://127.0.0.1:8001
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found in PATH
  pause
  exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
  echo [ERROR] npm not found. Install Node.js first
  pause
  exit /b 1
)

where yt-dlp >nul 2>&1
if errorlevel 1 (
  echo [WARN] yt-dlp not found - video link download will fail until installed
  echo        https://github.com/yt-dlp/yt-dlp/releases
  echo.
)

if not exist "frontend\node_modules\" (
  echo [INFO] First run: npm install...
  pushd frontend
  call npm install
  if errorlevel 1 (
    echo [ERROR] npm install failed
    popd
    pause
    exit /b 1
  )
  popd
  echo.
)

echo [1/2] Starting backend...
start "VideoBackend" cmd /k "%~dp0_run_backend.bat"

timeout /t 2 /nobreak >nul

echo [2/2] Starting frontend...
start "VideoFrontend" cmd /k "%~dp0_run_frontend.bat"

timeout /t 3 /nobreak >nul

echo.
echo Opening browser...
start "" "http://127.0.0.1:5173"

echo.
echo Done. Close Backend/Frontend windows to stop.
echo.
pause
