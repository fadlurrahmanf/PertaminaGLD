@echo off
rem SATU-SATUNYA file yang perlu dijalankan di PC baru (setelah git clone).
rem Urutan: 1) aktifkan penjaga push  2) pasang driver CH340  3) verifikasi handover.
rem Setelah selesai, jalankan start-handover.bat untuk memakai sistem.
setlocal EnableExtensions
title Setup PC Baru - Pertamina GLD
cd /d "%~dp0"
set "PAUSE_OFF=1"
set "FAILED="

echo ==== 1/3 Penjaga push (hook Git) ====
call "%~dp0tools\install_git_hooks.bat"
if errorlevel 1 set "FAILED=%FAILED% hook-git"

echo.
echo ==== 2/3 Driver CH340 ====
call "%~dp0tools\install_ch340_driver.bat"
if errorlevel 1 set "FAILED=%FAILED% driver-CH340"

echo.
echo ==== 3/3 Verifikasi handover ====
call "%~dp0verifikasi-handover.bat"
if errorlevel 1 set "FAILED=%FAILED% verifikasi"

echo.
echo ================ RINGKASAN ================
if defined FAILED (
  echo [GAGAL] Langkah bermasalah:%FAILED%
  echo Lihat pesan di atas dan tabel gejala di handover\README.md bagian "Jika ada yang tidak sesuai".
  pause
  exit /b 1
)
echo [OK] Semua langkah lulus. Jalankan start-handover.bat untuk memakai sistem.
echo Belum teruji otomatis: perangkat fisik. Colok satu CH dan satu GLD lalu cek log serial di Hub.
pause
exit /b 0
