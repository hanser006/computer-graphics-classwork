@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Fast path for the local course layout: cgs/extend + Python 3.11 (no venv needed)
set "LOCAL_PY=C:\Program Files\Python311\python.exe"
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%~dp0..\extend\glfw\glfw3.dll" if exist "%LOCAL_PY%" set "PY=%LOCAL_PY%"
if not "%PY%"=="%LOCAL_PY%" goto :venv
set "PYTHONPATH=%~dp0..\extend;%PYTHONPATH%"
"%PY%" -c "import numpy, OpenGL, glfw, pygame" >nul 2>nul
if not errorlevel 1 goto :launch

rem Standard path: project-local .venv created with Python 3.12 (fallback 3.13/3.11/py -3)
:venv
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto :check_deps
echo [UNFADED LIGHTCONE] Creating project venv .venv ...
py -3.12 -m venv .venv 2>nul
if not exist "%PY%" py -3.13 -m venv .venv 2>nul
if not exist "%PY%" py -3.11 -m venv .venv 2>nul
if not exist "%PY%" py -3 -m venv .venv 2>nul
if not exist "%PY%" python -m venv .venv 2>nul
if not exist "%PY%" goto :no_venv

:check_deps
"%PY%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [UNFADED LIGHTCONE] .venv uses Python 3.7 or older. Install Python 3.12 and delete .venv.
    pause
    exit /b 1
)
"%PY%" -c "import numpy, OpenGL, glfw, PIL, pygame, cv2" >nul 2>nul
if not errorlevel 1 goto :launch
echo [UNFADED LIGHTCONE] Installing dependencies into .venv ...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :install_failed
goto :launch

:no_venv
echo [UNFADED LIGHTCONE] Cannot create .venv. Install Python 3.10+ (3.12 recommended) with py launcher.
pause
exit /b 1

:install_failed
echo [UNFADED LIGHTCONE] Dependency install failed. Use Python 3.10+ (3.12 recommended) and check network.
pause
exit /b 1

:launch
"%PY%" main.py %*
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" goto :eof
echo.
echo [UNFADED LIGHTCONE] Exit code %RC%
pause
