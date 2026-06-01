@echo off
cd /d "%~dp0"
echo Starting WhatsApp Excel Broadcast Automation...
echo.
py run.py
if errorlevel 1 (
  echo.
  echo The app stopped with an error. Read the message above, then press any key.
  pause >nul
)
