@echo off
cd /d "%~dp0" || exit /b 1
call start_demo.cmd --bundled
