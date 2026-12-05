@echo off
setlocal

if exist "%~dp0Rewave.exe" (
    "%~dp0Rewave.exe" --browser %*
    exit /b
)

set "REWAVE_PYTHON=%LOCALAPPDATA%\Rewave\venv\Scripts\python.exe"
if not exist "%REWAVE_PYTHON%" (
    echo Open Rewave.exe first, or run setup.cmd from the source project.
    pause
    exit /b 1
)

"%REWAVE_PYTHON%" -B "%~dp0app.py" %*
exit /b %errorlevel%
