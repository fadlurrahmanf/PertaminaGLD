@echo off
rem Pasang driver CH340 dari paket bertanda tangan di repository (perlu izin Administrator).
rem   tools\install_ch340_driver.bat            -> pasang (otomatis minta UAC jika perlu)
rem   tools\install_ch340_driver.bat /check     -> hanya periksa, tidak memasang
setlocal EnableExtensions
cd /d "%~dp0.."
if /i "%~1"=="/check" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_ch340_driver.ps1" -CheckOnly
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_ch340_driver.ps1"
)
exit /b %ERRORLEVEL%
