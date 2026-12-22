@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=python"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import netCDF4" 2>nul || "%PY%" -m pip install netCDF4
if errorlevel 1 goto fail
"%PY%" -B ml\import_spei.py %*
if errorlevel 1 goto fail
call start_demo.cmd --bundled
exit /b
:fail
pause
exit /b 1
