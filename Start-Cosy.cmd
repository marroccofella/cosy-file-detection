@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "MODE="
echo Cosy File Detection - local audit
choice /C AC /N /M "A = read-only audit (default), C = review for permanent cleanup: " /T 15 /D A
if "%ERRORLEVEL%"=="2" set "MODE=--cleanup"
for %%P in ("%LOCALAPPDATA%\PromptusAI\promptus12\python.exe" "%LOCALAPPDATA%\PromptusAI\cosy\venv\Scripts\python.exe") do (
  if exist "%%~P" (
    "%%~P" -E -s -B local_app.py %MODE%
    goto done
  )
)
where py >nul 2>nul
if errorlevel 1 (
  python -E -s -B local_app.py %MODE%
) else (
  py -3 -E -s -B local_app.py %MODE%
)
:done
if errorlevel 1 pause
