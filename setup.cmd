@echo off
setlocal

set "REWAVE_TORCH=cu128"
if /i "%~1"=="cpu" set "REWAVE_TORCH=cpu"
if not "%~1"=="" if /i not "%~1"=="cuda" if /i not "%~1"=="cpu" (
    echo Usage: setup.cmd [cuda^|cpu]
    exit /b 2
)

rem requirements.lock pins every package with hashes and names the PyTorch version.
set "REWAVE_TORCH_VERSION="
for /f "tokens=3" %%v in ('findstr /b /c:"# rewave-torch: " "%~dp0requirements.lock"') do set "REWAVE_TORCH_VERSION=%%v"
if not defined REWAVE_TORCH_VERSION (
    echo requirements.lock does not name a PyTorch version.
    exit /b 1
)

set "REWAVE_VENV=%LOCALAPPDATA%\Rewave\venv"
set "REWAVE_PYTHON=%REWAVE_VENV%\Scripts\python.exe"
if not exist "%REWAVE_PYTHON%" (
    py -3.11 -m venv "%REWAVE_VENV%"
    if errorlevel 1 (
        echo Rewave requires 64-bit Python 3.11 with the Windows py launcher.
        exit /b 1
    )
)

"%REWAVE_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
"%REWAVE_PYTHON%" -m pip install --require-hashes -r "%~dp0requirements.lock"
if errorlevel 1 exit /b 1
"%REWAVE_PYTHON%" -m pip install --no-deps "torch==%REWAVE_TORCH_VERSION%+%REWAVE_TORCH%" --index-url "https://download.pytorch.org/whl/%REWAVE_TORCH%"
if errorlevel 1 exit /b 1
"%REWAVE_PYTHON%" -m pip check
if errorlevel 1 exit /b 1

echo Rewave is ready. Run app.cmd to open the interface.
