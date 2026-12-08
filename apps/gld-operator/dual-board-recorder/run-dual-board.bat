@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY_EXE=%~dp0..\python-embed\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
echo Buka Chrome ke http://127.0.0.1:5186/
"%PY_EXE%" recorder.py
endlocal
