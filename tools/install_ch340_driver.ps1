<#
Pasang driver CH340 (WCH) dari paket bertanda tangan di handover\drivers\ch340-windows-x64.
  -CheckOnly : hanya periksa (tanpa memasang, tanpa admin).
Langkah: periksa Windows x64 -> verifikasi hash+tanda tangan paket -> cek sudah terpasang
-> (naik ke Administrator) -> pnputil /add-driver -> verifikasi ulang -> laporkan COM.
#>
param([switch]$CheckOnly, [switch]$Elevated, [switch]$NoPause)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$dir  = Join-Path $repo 'handover\drivers\ch340-windows-x64'
$manifestPath = Join-Path $dir 'driver-manifest.json'
$exit = 0
function Say($t, $tag = 'INFO') { Write-Host ("[{0}] {1}" -f $tag, $t) }
function Done($code) {
  if (-not $NoPause -and -not $CheckOnly) { Write-Host ''; Read-Host 'Tekan Enter untuk menutup' | Out-Null }
  exit $code
}
function Get-Ch340Installed {
  $out = & pnputil.exe /enum-drivers 2>&1 | Out-String
  return ($out -match '(?im)^\s*Original Name:\s*ch341ser\.inf\s*$') -or ($out -match '(?im)ch341ser\.inf')
}

try {
  if (-not [Environment]::Is64BitOperatingSystem) { Say 'Paket ini hanya untuk Windows 64-bit. Pasang driver CH340 sesuai arsitektur dari situs WCH.' 'GAGAL'; Done 1 }
  if (-not (Test-Path $manifestPath)) { Say "Paket driver tidak ada: $dir . Jalankan git pull sampai lengkap." 'GAGAL'; Done 1 }

  # 1. Verifikasi isi paket terhadap manifest (hash + ukuran)
  $manifest = Get-Content $manifestPath -Raw | ConvertFrom-Json
  foreach ($f in $manifest.files) {
    $p = Join-Path $dir $f.path
    if (-not (Test-Path $p)) { Say "File driver hilang: $($f.path). Jalankan git pull / git checkout -- handover/drivers." 'GAGAL'; Done 1 }
    $h = (Get-FileHash $p -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $f.sha256.ToLower()) { Say "Hash tidak cocok: $($f.path). Paket rusak atau berubah (periksa autocrlf; folder ini harus -text). Jangan dipasang." 'GAGAL'; Done 1 }
  }
  Say "Isi paket cocok dengan manifest ($($manifest.files.Count) file, versi $($manifest.driverVersion))." 'OK'

  # 2. Tanda tangan katalog
  $sig = Get-AuthenticodeSignature (Join-Path $dir 'ch341ser.cat')
  if ($sig.Status -ne 'Valid') { Say "Tanda tangan katalog tidak valid ($($sig.Status)). Jangan dipasang." 'GAGAL'; Done 1 }
  Say 'Tanda tangan katalog valid.' 'OK'

  # 3. Sudah terpasang?
  if (Get-Ch340Installed) {
    Say 'Driver CH340 sudah ada di Driver Store. Tidak perlu memasang lagi.' 'OK'
  } elseif ($CheckOnly) {
    Say 'Driver CH340 BELUM terpasang. Jalankan tools\install_ch340_driver.bat tanpa -CheckOnly.' 'PERINGATAN'
    exit 3
  } else {
    # 4. Admin
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) {
      if ($Elevated) { Say 'Masih bukan Administrator setelah mencoba naik hak akses.' 'GAGAL'; Done 1 }
      Say 'Memerlukan izin Administrator. Setujui prompt UAC yang muncul...' 'INFO'
      try {
        $args = @('-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$PSCommandPath`"",'-Elevated','-NoPause')
        $proc = Start-Process (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $args -Wait -PassThru
        if ($proc.ExitCode -eq 0) { Say 'Pemasangan selesai (lihat jendela admin). Memeriksa ulang...' 'OK' }
        else { Say "Pemasangan oleh jendela admin gagal (kode $($proc.ExitCode))." 'GAGAL'; Done 1 }
      } catch {
        Say 'Izin Administrator ditolak/dibatalkan. Klik kanan tools\install_ch340_driver.bat > Run as administrator, atau pasang manual: klik kanan ch341ser.inf > Install.' 'GAGAL'; Done 1
      }
    } else {
      # 5. Pasang
      Say 'Memasang driver...' 'INFO'
      $out = & pnputil.exe /add-driver (Join-Path $dir 'ch341ser.inf') /install 2>&1 | Out-String
      $code = $LASTEXITCODE
      Write-Host $out
      if ($code -ne 0 -and $code -ne 3010) { Say "pnputil gagal (kode $code). Lihat pesan di atas; coba Run as administrator atau matikan sementara pemblokir keamanan yang menolak driver." 'GAGAL'; Done 1 }
      if ($code -eq 3010) { Say 'Pemasangan berhasil, tetapi Windows meminta RESTART.' 'PERINGATAN' }
    }
    if (-not (Get-Ch340Installed)) { Say 'Driver belum terdeteksi setelah pemasangan. Restart PC lalu jalankan -CheckOnly.' 'PERINGATAN'; Done 2 }
    Say 'Driver CH340 terpasang.' 'OK'
  }

  # 6. Perangkat terdeteksi?
  $ports = @(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'CH340|CH341' })
  if ($ports.Count -gt 0) { $ports | ForEach-Object { Say $_.Name 'PERANGKAT' } }
  else { Say 'Belum ada papan CH340 terdeteksi. Colok USB papan (pakai kabel DATA, bukan kabel charge saja), lalu cek Device Manager > Ports (COM & LPT).' 'INFO' }
  Done 0
} catch {
  Say ("Kesalahan tak terduga: " + $_.Exception.Message) 'GAGAL'
  Done 1
}
