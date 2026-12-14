@echo off
setlocal
title Pertamina GLD - Full Handover
cd /d "%~dp0"
rem Aktifkan hook pre-push otomatis (diam-diam, tidak pernah memblokir).
call "%~dp0tools\install_git_hooks.bat" /quiet
set PYTHONUTF8=1
"%~dp0apps\gld-operator\python-embed\python.exe" "%~dp0tools\handover_stack.py" %*
set "HANDOVER_EXIT=%ERRORLEVEL%"
if not "%HANDOVER_EXIT%"=="0" pause
endlocal & exit /b %HANDOVER_EXIT%
