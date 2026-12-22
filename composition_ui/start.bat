@echo off
setlocal
cd /d "%~dp0"
rem Pure ASCII on purpose: no Chinese path in this file, so codepage cannot garble it.
rem Locate the LLaMA-Factory venv via %USERPROFILE% (expands to the user folder at runtime).
set "PY="
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY=%~dp0..\.venv\Scripts\python.exe"
if not defined PY if exist "%USERPROFILE%\LLaMA-Factory\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\LLaMA-Factory\.venv\Scripts\python.exe"
if not defined PY (
  echo [ERROR] LLaMA-Factory venv python not found. Looked in:
  echo   %~dp0..\.venv\Scripts\python.exe
  echo   %USERPROFILE%\LLaMA-Factory\.venv\Scripts\python.exe
  echo Not falling back to system python ^(it has no CUDA torch / bitsandbytes^).
  pause
  exit /b 1
)
echo Using Python: %PY%
set PYTHONUTF8=1
"%PY%" app.py
pause
