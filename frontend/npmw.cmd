@echo off
rem Runs npm with the portable Node.js in ..\.tools\node, or the installed one if that folder is missing.
rem setlocal puts the folder and PATH back afterwards, for scripts that call this one.
setlocal
if exist "%~dp0..\.tools\node\npm.cmd" set "PATH=%~dp0..\.tools\node;%PATH%"
cd /d "%~dp0"
call npm %*
exit /b %errorlevel%
