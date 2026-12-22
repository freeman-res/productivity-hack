@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=python"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
set "RUN=%~1"
if not defined RUN set "RUN=%USERPROFILE%\Desktop\хакатон по полям\runs_winter\20261222_005153_212848"
if not exist "%RUN%\run.json" (
  echo Перетащите папку своего запуска с run.json и шестью моделями на explain_local.cmd
  pause
  exit /b 1
)
echo Путь к моделям "%RUN%"
echo Загружайте только свои доверенные модели joblib.
choice /C YN /M "Load trusted local models"
if errorlevel 2 exit /b 1
"%PY%" -B ml\explain_local.py "%RUN%"
if errorlevel 1 pause
