@echo off
rem Mengaktifkan pemeriksaan otomatis sebelum "git push" (hook pre-push).
rem Pakai:  tools\install_git_hooks.bat          (interaktif, menjalankan uji hook)
rem         tools\install_git_hooks.bat /quiet   (dipanggil launcher; tidak pernah memblokir)
setlocal EnableExtensions
set "QUIET=0"
if /i "%~1"=="/quiet" set "QUIET=1"
cd /d "%~dp0.." || goto :fail_cd

where git >nul 2>&1
if errorlevel 1 (
  set "MSG=Git tidak ditemukan di PATH. Pasang Git for Windows dari git-scm.com lalu jalankan ulang."
  goto :fail
)
git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 (
  set "MSG=Folder ini bukan clone Git, mungkin hasil Download ZIP. Gunakan git clone agar push dan hook bekerja."
  goto :fail
)
if not exist ".githooks\pre-push" (
  set "MSG=File .githooks\pre-push tidak ada. Jalankan git pull sampai lengkap, lalu ulangi."
  goto :fail
)
if not exist "tools\verify_handover.py" (
  set "MSG=tools\verify_handover.py tidak ada. Repository belum lengkap; jalankan git pull."
  goto :fail
)

set "PYNOTE="
if not exist "apps\gld-operator\python-embed\python.exe" (
  where python >nul 2>&1
  if errorlevel 1 (
    set "MSG=Python bawaan di apps\gld-operator\python-embed tidak ada dan Python sistem tidak ditemukan. Hook tidak dapat memeriksa handover; lengkapi repository dengan git pull."
    goto :fail
  )
  set "PYNOTE=Python bawaan tidak ada; hook akan memakai Python sistem."
)

git config core.hooksPath .githooks
if errorlevel 1 (
  set "MSG=Gagal menulis konfigurasi Git: git config core.hooksPath."
  goto :fail
)
git config core.longpaths true >nul 2>&1

set "ACTUAL="
for /f "delims=" %%A in ('git config --get core.hooksPath') do set "ACTUAL=%%A"
if /i not "%ACTUAL%"==".githooks" (
  set "MSG=Hook tidak aktif: core.hooksPath bernilai %ACTUAL% . Periksa konfigurasi Git system atau global yang menimpa nilai repo."
  goto :fail
)

if "%QUIET%"=="1" exit /b 0

if defined PYNOTE echo [PERINGATAN] %PYNOTE%
echo [OK] core.hooksPath = .githooks (hook pre-push aktif untuk clone ini).
echo Menguji hook sekali (sekitar 10 detik)...
git hook run --ignore-missing pre-push >nul 2>&1
set "HOOKRC=%ERRORLEVEL%"
if "%HOOKRC%"=="0" (
  echo [OK] Uji hook lulus: hash handover cocok.
  if not defined PAUSE_OFF pause
  exit /b 0
)
echo [PERINGATAN] Uji hook mengembalikan kode %HOOKRC%.
echo   - Jika muncul tanda silang: hash handover tidak cocok. Lihat panduan di handover\README.md bagian "Jika hash tidak cocok".
echo   - Jika Git lama (di bawah 2.36) perintah "git hook run" tidak ada; jalankan verifikasi manual:
echo     apps\gld-operator\python-embed\python.exe -B tools\verify_handover.py --repo-root . --static-only
if not defined PAUSE_OFF pause
exit /b 2

:fail_cd
echo [GAGAL] Tidak dapat masuk ke folder repository.
exit /b 1

:fail
if "%QUIET%"=="1" (
  echo [PERINGATAN] Hook push tidak aktif: %MSG%
  exit /b 0
)
echo [GAGAL] %MSG%
echo Tanpa hook, push tidak diperiksa lokal; CI GitHub tetap memeriksa handover.
if not defined PAUSE_OFF pause
exit /b 1
