@echo off
rem Pasang driver CH340 dari paket bertanda tangan di repository (perlu izin Administrator).
rem   tools\install_ch340_driver.bat            -> pasang (otomatis minta UAC jika perlu)
rem   tools\install_ch340_driver.bat /check     -> hanya periksa, tidak memasang
setlocal EnableExtensions
cd /d "%~dp0.."
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell.exe"
set "NOPAUSE="
if defined PAUSE_OFF set "NOPAUSE=-NoPause"
if /i "%~1"=="/check" (
  "%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_ch340_driver.ps1" -CheckOnly %NOPAUSE%
) else (
  "%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_ch340_driver.ps1" %NOPAUSE%
)
exit /b %ERRORLEVEL%
