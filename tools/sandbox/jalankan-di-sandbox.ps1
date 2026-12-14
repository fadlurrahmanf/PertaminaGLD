# Berjalan DI DALAM Windows Sandbox. Meniru PC baru: clone dari GitHub lalu setup-pc-baru.bat.
$ErrorActionPreference = 'Continue'
$log = 'C:\Hasil\log.txt'
"Mulai: $(Get-Date -Format s)" | Set-Content -Encoding utf8 $log
function L($m) { Write-Host $m; Add-Content -Path $log -Value $m -Encoding utf8 }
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
L '--- salin laporan diagnostik ---'
$rep = Get-ChildItem "$dest\output\handover-verification" -Recurse -Filter report.json -ErrorAction SilentlyContinue
foreach ($r in $rep) { Copy-Item $r.FullName "C:\Hasil\report-$($r.Directory.Name).json" -Force; L "disalin: $($r.FullName)" }
Get-ChildItem "$dest\output" -Recurse -Include *.log,*.txt -ErrorAction SilentlyContinue | Select-Object -First 40 | ForEach-Object { Copy-Item $_.FullName ("C:\Hasil\diag-" + $_.Name) -Force -ErrorAction SilentlyContinue; L "diag: $($_.FullName)" }
Get-WinEvent -FilterHashtable @{LogName='Application';Level=2;StartTime=(Get-Date).AddMinutes(-30)} -MaxEvents 15 -ErrorAction SilentlyContinue | ForEach-Object { L "EVT: $($_.ProviderName): $($_.Message.Split([char]10)[0])" }
L "Selesai: $(Get-Date -Format s)"
