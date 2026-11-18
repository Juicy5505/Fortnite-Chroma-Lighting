@echo off
setlocal
set "CHROMA_PY=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%CHROMA_PY%" set "CHROMA_PY=%~dp0..\.venv\Scripts\pythonw.exe"
if not exist "%CHROMA_PY%" (
  echo Run Setup Fortnite Chroma.cmd first.
  pause
  exit /b 1
)
start "Fortnite Chroma Automatic" "%CHROMA_PY%" "%~dp0runtime\watchdog.py"
start "Fortnite Chroma" "%CHROMA_PY%" "%~dp0runtime\controller.py" --start
