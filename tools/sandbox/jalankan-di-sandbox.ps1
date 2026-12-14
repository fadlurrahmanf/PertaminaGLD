# Berjalan DI DALAM Windows Sandbox. Meniru PC baru: clone dari GitHub lalu setup-pc-baru.bat.
$ErrorActionPreference = 'Continue'
$log = 'C:\Hasil\log.txt'
"Mulai: $(Get-Date -Format s)" | Set-Content $log
function L($m) { $m | Tee-Object -FilePath $log -Append }
$env:PATH += ';C:\GitHost\cmd'
$free = [math]::Floor((Get-PSDrive C).Free/1GB)
L "Ruang kosong sandbox: $free GB"
L "python di PATH: $([bool](Get-Command python -ErrorAction SilentlyContinue))  node di PATH: $([bool](Get-Command node -ErrorAction SilentlyContinue))"
$dest = 'C:\GLD\PertaminaGLD'
New-Item -ItemType Directory -Force 'C:\GLD' | Out-Null
L '--- git clone ---'
& git clone https://github.com/fadlurrahmanf/PertaminaGLD $dest 2>&1 | ForEach-Object { L "$_" }
if (-not (Test-Path "$dest\setup-pc-baru.bat")) { L 'GAGAL: clone tidak berhasil'; exit 1 }
Set-Location $dest
L '--- setup-pc-baru.bat ---'
$env:PAUSE_OFF = '1'
cmd.exe /c ".\setup-pc-baru.bat < nul" 2>&1 | ForEach-Object { L "$_" }
L "Kode keluar setup: $LASTEXITCODE"
L '--- driver CH340 terpasang? ---'
pnputil /enum-drivers | Select-String -Context 0,4 'ch341ser' | ForEach-Object { L "$_" }
L "Selesai: $(Get-Date -Format s)"
