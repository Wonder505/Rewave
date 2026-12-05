@echo off
setlocal

set "REWAVE_PYTHON=%LOCALAPPDATA%\Rewave\venv\Scripts\python.exe"
if not exist "%REWAVE_PYTHON%" (
    echo Run setup.cmd to install Rewave, or setup.cmd cpu for a CPU-only installation.
    exit /b 1
)

if "%~1"=="" (
    if exist "%~dp0asserts\input_wav.wav" (
        "%REWAVE_PYTHON%" -B "%~dp0inference.py" --in_wav "%~dp0asserts\input_wav.wav" --out_wav "%~dp0output.wav"
    ) else (
        "%REWAVE_PYTHON%" -B "%~dp0inference.py" --help
    )
) else (
    "%REWAVE_PYTHON%" -B "%~dp0inference.py" %*
)
exit /b %errorlevel%
