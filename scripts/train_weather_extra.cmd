@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=python"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
"%PY%" -B -u ml\train_weather_extra.py %*
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" echo ERROR %EXITCODE%. See the message above.
if "%~1"=="" pause
exit /b %EXITCODE%
