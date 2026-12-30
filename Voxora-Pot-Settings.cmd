@echo off
setlocal
set "app=%~dp0.venv\Scripts\voxora-pot-settings.exe"
if not exist "%app%" (
    echo Install Voxora Pot into .venv first. See README.md.
    pause
    exit /b 1
)
start "" "%app%"
