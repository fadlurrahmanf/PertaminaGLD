@echo off
rem Jalankan sekali per clone: mengaktifkan pemeriksaan otomatis sebelum git push.
cd /d "%~dp0.."
git config core.hooksPath .githooks
echo Git hook aktif: pre-push akan memeriksa integritas handover.
