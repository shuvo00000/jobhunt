@echo off
rem Starts JobHunt in the background, without a window. Open http://127.0.0.1:8000 to use it.
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe -m backend %*
