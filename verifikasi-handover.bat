@echo off
chcp 65001 >nul
setlocal
title Verifikasi_Handover_GLD
cd /d "%~dp0"
rem Aktifkan hook pre-push otomatis (diam-diam, tidak pernah memblokir).
call "%~dp0tools\install_git_hooks.bat" /quiet
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PGL_VERIFY_PYTHON=%~dp0apps\gld-operator\python-embed\python.exe"
if not exist "%PGL_VERIFY_PYTHON%" (
  echo ERROR: Runtime Python bawaan tidak ditemukan. Pull repository secara lengkap.
  if not defined PAUSE_OFF pause
  exit /b 1
)
"%PGL_VERIFY_PYTHON%" -B "%~dp0tools\verify_handover.py" --repo-root "%~dp0." %*
set "PGL_VERIFY_EXIT=%ERRORLEVEL%"
title Verifikasi_Handover_GLD
echo.
echo Pemeriksaan selesai. Baca hasil dan lokasi laporan di atas.
if not defined PAUSE_OFF pause
endlocal & exit /b %PGL_VERIFY_EXIT%
