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
L '--- uji stack dengan traceback (jalur dalam, sama seperti verifikasi) ---'
$ck = Get-ChildItem "$dest\output\handover-verification" -Directory -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName 'clean-checkout' } | Where-Object { Test-Path $_ } | Select-Object -Last 1
if ($ck) {
  $py = "$ck\apps\gld-operator\python-embed\python.exe"
  L "clean-checkout: $ck (panjang jalur: $($ck.Length))"
  & $py -B C:\Hasil\trace_wrapper.py $ck "$ck\w2" 2>&1 | Out-File -Encoding utf8 C:\Hasil\diag-trace.txt
  L "trace selesai, kode: $LASTEXITCODE"
} else { L 'clean-checkout tidak ditemukan' }
L '--- salin laporan diagnostik ---'
$rep = Get-ChildItem "$dest\output\handover-verification" -Recurse -Filter report.json -ErrorAction SilentlyContinue
foreach ($r in $rep) { Copy-Item $r.FullName "C:\Hasil\report-$($r.Directory.Name).json" -Force; L "disalin: $($r.FullName)" }
Get-ChildItem "$dest\output\handover-verification" -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch 'clean-checkout\\(apps|tools|docs|handover)' -and ($_.Name -in 'stack-diagnostic.log','stack-result.json' -or $_.Extension -eq '.log') } | Select-Object -First 30 | ForEach-Object { Copy-Item $_.FullName ("C:\Hasil\diag-" + $_.Name) -Force -ErrorAction SilentlyContinue; L "diag: $($_.FullName)" }
Get-WinEvent -FilterHashtable @{LogName='Application';Level=2;StartTime=(Get-Date).AddMinutes(-30)} -MaxEvents 15 -ErrorAction SilentlyContinue | ForEach-Object { L "EVT: $($_.ProviderName): $($_.Message.Split([char]10)[0])" }
L "Selesai: $(Get-Date -Format s)"
