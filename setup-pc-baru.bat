@echo off
rem SATU-SATUNYA file yang perlu dijalankan di PC baru (setelah git clone).
rem Urutan: 1) aktifkan penjaga push  2) pasang driver CH340  3) verifikasi handover.
rem Setelah selesai, jalankan start-handover.bat untuk memakai sistem.
setlocal EnableExtensions
title Setup PC Baru - Pertamina GLD
cd /d "%~dp0"
set "PAUSE_OFF=1"
set "FAILED="

echo ==== 0/3 Prasyarat ====
set "PSX=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PSX%" set "PSX=powershell.exe"
set "FREEGB="
set "DRV=%~d0"
set "DRV=%DRV:~0,1%"
"%PSX%" -NoProfile -Command "exit [int][math]::Floor((Get-PSDrive -Name %DRV%).Free/1GB)"
set "FREEGB=%errorlevel%"
if not defined GLD_MIN_FREE_GB set "GLD_MIN_FREE_GB=10"
if %FREEGB% LSS %GLD_MIN_FREE_GB% goto :space_low
echo [OK] Ruang kosong %FREEGB% GB.
goto :space_done
:space_low
echo [GAGAL] Ruang kosong di drive ini hanya %FREEGB% GB. Verifikasi menyalin sekitar 3 GB dan butuh minimal %GLD_MIN_FREE_GB% GB kosong.
echo Kosongkan disk atau pindahkan folder ini ke drive lain, lalu jalankan ulang.
pause
exit /b 1
:space_done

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
