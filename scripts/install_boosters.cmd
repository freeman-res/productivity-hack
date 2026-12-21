@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=python"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
"%PY%" -m pip install --only-binary=:all: --target ".ml_lib" --upgrade --no-deps -r ml\boosters.txt
if errorlevel 1 goto failed
"%PY%" -u ml\train.py --require-extras --smoke
if errorlevel 1 goto failed
echo OK. Run train.cmd to start training.
pause
exit /b 0
:failed
echo Installation or test failed. Offline training: train.cmd --core
pause
exit /b 1
