@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" model_studio.py
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python model_studio.py
  ) else (
    py -3 model_studio.py
  )
)
if errorlevel 1 pause
