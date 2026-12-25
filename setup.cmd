@echo off
rem Installs JobHunt in this folder. Run it again after an update. Nothing outside this folder is changed.
rem Use "setup.cmd --quiet" in scripts, so that it does not wait for a key at the end.
setlocal
cd /d "%~dp0"
call :install
set "RESULT=%errorlevel%"
echo.
if "%RESULT%"=="0" (echo Done. Double-click start-jobhunt.cmd, then open http://127.0.0.1:8000) else (echo JobHunt was not installed. The message above says why.)
if /i not "%~1"=="--quiet" pause
exit /b %RESULT%

:install
set "PYTHON="
where py >nul 2>nul && set "PYTHON=py -3"
if not defined PYTHON where python >nul 2>nul && set "PYTHON=python"
if not defined PYTHON echo Python was not found. Install Python 3.10 or later from https://www.python.org/downloads/ and run this again.& exit /b 1
%PYTHON% -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 echo Python 3.10 or later is needed. Get it from https://www.python.org/downloads/ and run this again.& exit /b 1
if exist .tools\node\npm.cmd goto packages
where npm >nul 2>nul
if errorlevel 1 echo Node.js was not found. Install Node.js 22 or later from https://nodejs.org/ and run this again.& exit /b 1

:packages
echo [1/3] Python packages
if not exist .venv\Scripts\python.exe %PYTHON% -m venv .venv
if errorlevel 1 exit /b 1
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 exit /b 1
echo [2/3] Interface packages
call frontend\npmw.cmd ci --no-fund --no-audit --loglevel=error
if errorlevel 1 exit /b 1
echo [3/3] Building the interface
call frontend\npmw.cmd run build --silent
if errorlevel 1 exit /b 1
if not exist .env copy .env.example .env >nul
exit /b 0
