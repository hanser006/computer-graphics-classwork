@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "%~dp0..\cgs\extend" set "PYTHONPATH=%~dp0..\cgs\extend;%PYTHONPATH%"

set "PY=python"
"%PY%" --version >nul 2>nul || set "PY=py -3"

"%PY%" main.py %*
if not errorlevel 1 goto :eof
echo.
echo [PRISM VAULT] 缺少依赖，正在安装...
"%PY%" -m pip install -r requirements.txt
"%PY%" main.py %*
pause
