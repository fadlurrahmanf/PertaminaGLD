# Handover seluruh sistem GLD ke PC Windows x64

Paket ini membawa Operator Hub dan bridge GLD/CH/Gateway, tiga firmware final,
runtime Python/Node.js/Node-RED/MariaDB, modul MQTT/database, driver CH340,
konfigurasi aktif, serta histori yang ditemukan pada PC sumber.

## Cara pakai di PC pengganti

Untuk uji Dataset pada PC kedua, setelah pull dan saat masih ada Internet,
jalankan `Uji-Dataset-PC2.bat 1002` dari root repository. Satu jendela terminal
akan memverifikasi stack, meminta operator menghubungkan Wi-Fi ke hotspot GLD,
memeriksa rute/TCP 81/Hello tanpa mengirim perintah GLD, lalu menjalankan Hub
di terminal yang terlihat. Buka `http://127.0.0.1:5173/` di browser Codex;
skrip tidak membuka Chrome.
Skrip tidak meng-upload firmware atau mereset NVS. Uji fungsi Dataset tetap
memerlukan operator menekan Start/Stop dan memeriksa CSV pada PC kedua.

1. Pull `master` terbaru dari GitHub di PC pengganti. Gunakan path pendek,
   misalnya `C:\GLD\PertaminaGLD`, agar runtime Node-RED tidak melewati batas
   path Windows. Laporan verifikasi lokal tidak memeriksa GitHub; cocokkan SHA
   commit bila perlu.
2. Jalankan `verifikasi-handover.bat` dari root repository. Jendela menampilkan
   daftar pemeriksaan, tanda centang/silang, hitungan `xx/xx`, dan kesimpulan.
   Tunggu sampai selesai. Pemeriksaan menjalankan salinan stack pada port
   terpisah, tanpa membuka COM atau mengubah GLD.
3. Untuk penggunaan sebenarnya, tutup Hub/stack lama melalui terminalnya
   setelah rekaman selesai, lalu jalankan `start-handover.bat`. Terminal tetap
   terlihat dan browser Hub dibuka. Jangan menjalankan dua launcher sekaligus.
4. Jika driver CH340 belum terpasang, jalankan `tools\install_ch340_driver.bat`
   (setujui prompt UAC). Skrip memeriksa hash dan tanda tangan paket, memasang
   dengan `pnputil`, lalu melaporkan hasilnya. `tools\install_ch340_driver.bat /check`
   hanya memeriksa tanpa memasang. Verifier handover sendiri tidak memasang apa pun.
5. Sambungkan perangkat, pilih COM yang benar pada PC tersebut, dan periksa
   status perangkat. Untuk Dataset Wi-Fi gunakan catu 24 V dan hotspot GLD.
   Koneksi hotspot lokal tidak menyediakan Internet.
   Jika Connect gagal, sambungkan Wi-Fi ke hotspot GLD lalu jalankan
   `tools\Run-GLD-WiFi-Check.cmd 1002` dengan ID GLD yang sesuai saat Hub
   tidak merekam. Diagnostik baca saja memeriksa SSID, rute, TCP 81 dan Hello;
   hasil tersimpan di `output\diagnostics`.
6. Selesaikan rekaman dengan Stop sebelum menutup aplikasi. Tekan `Ctrl+C`
   pada terminal launcher untuk menghentikan layanan yang dibuat launcher.

Tidak perlu compile firmware atau memasang Node.js/Node-RED/MariaDB global.
Windows, Git untuk pull, browser, akses USB/jaringan, dan izin driver tetap
merupakan prasyarat PC. Pengaturan firewall/router perangkat lapangan mengikuti
jaringan yang dipakai; tidak diubah otomatis oleh verifier.
Jika PC belum memiliki alamat LAN, launcher handover menjalankan broker MQTT
di loopback agar Hub, Dataset lokal, Node-RED dan database tetap dapat dibuka.
Dalam kondisi ini CH/Gateway atau perangkat jaringan lain belum dapat mengakses
broker dari luar PC; sambungkan LAN yang sesuai untuk operasi jaringan penuh.

## Checklist PC baru dari nol

Jalankan berurutan. Setiap langkah punya tanda berhasil dan tindakan jika gagal.

1. **Prasyarat PC**: Windows 10/11 64-bit, Git for Windows, ruang kosong minimal
   12 GB (repo 3,3 GB + salinan uji 3 GB), kabel USB data. `setup-pc-baru.bat`
   menolak jalan jika ruang kosong di drive kurang dari 10 GB. Setiap verifikasi
   yang gagal meninggalkan salinan sekitar 3 GB di `output\handover-verification`;
   hapus folder itu sebelum mengulang jika disk menipis. Uji stack juga memakai
   folder kerja pendek `<drive>\gv\vXXXX` (menghindari batas 260 karakter Windows
   jika jalur panjang tidak diaktifkan); folder itu aman dihapus setelah verifikasi.
2. **Clone**: `git clone https://github.com/fadlurrahmanf/PertaminaGLD C:\GLD\PertaminaGLD`
   (jangan Download ZIP dan jangan path panjang).
3. **Setup otomatis**: klik dua kali `setup-pc-baru.bat` (satu-satunya file yang
   perlu dijalankan). Ia mengaktifkan penjaga push, memasang driver CH340
   (setujui prompt UAC), lalu menjalankan verifikasi handover. Tanda berhasil:
   `[OK] Semua langkah lulus` dan `24/24`.
   File di `tools\` (`install_git_hooks.bat`, `install_ch340_driver.bat`) hanyalah
   bagian dalam skrip ini; jalankan sendiri hanya untuk mengulang satu langkah.
4. **Jalankan**: `start-handover.bat`, atau `apps\operator-hub\run-operator-hub.bat`
   untuk Hub saja. Buka `http://127.0.0.1:5173/`, pilih COM, Connect.
5. **Bukti perangkat**: colok satu CH dan satu GLD, Connect, lihat log serial.
   Ini satu-satunya langkah yang tidak dibuktikan oleh verifikasi otomatis.

### Jika ada yang tidak sesuai

| Gejala | Penyebab umum | Tindakan |
|---|---|---|
| `clone` gagal: path too long / `Filename too long` | Path Windows 260 karakter | `git config --global core.longpaths true`, clone ke `C:\GLD` |
| `No space left on device` saat clone/verifikasi | Disk penuh | Kosongkan minimal 12 GB; hapus folder `output\handover-verification\*` lama |
| Verifikasi gagal di 01 atau 02 (hash) | `handover/state` diubah tanpa memperbarui hash, atau akhir baris diubah | Lihat "Jika hash tidak cocok" di bawah |
| Verifikasi gagal di 17-24 dengan `OSError` | Disk penuh atau path terlalu panjang | Pindah ke `C:\GLD`, kosongkan disk |
| `python.exe` / `node.exe` diblokir | Antivirus atau SmartScreen | Izinkan folder repo di antivirus; jangan pakai ZIP (tanda "Mark of the Web") |
| `.bat` error `label` / `batch label not found` | File `.bat` berakhir baris LF | `git config core.autocrlf true`, lalu `git rm --cached -r . && git reset --hard`, atau clone ulang (`.gitattributes` sudah memaksa CRLF) |
| Port 5173/5174/5273/5373/1884/1880 bentrok | Hub/stack lama masih jalan | Tutup terminal launcher lama (Ctrl+C); preflight Hub menampilkan port yang dipakai |
| COM port tidak muncul | Driver belum ada, kabel hanya charge, board tidak boot | `tools\install_ch340_driver.bat /check`; ganti kabel data; cek Device Manager > Ports |
| UAC ditolak saat pasang driver | Bukan admin | Klik kanan `install_ch340_driver.bat` > Run as administrator |
| Windows meminta restart setelah driver | Kode 3010 dari pnputil | Restart, lalu `install_ch340_driver.bat /check` |
| Git menolak push dengan `PUSH DIBATALKAN` | Hash handover tidak cocok (hook pre-push) | Lihat "Jika hash tidak cocok" |
| `git hook run` tidak dikenal | Git lebih lama dari 2.36 | Update Git, atau jalankan `verify_handover.py --static-only` manual |

### Jika hash tidak cocok

Hash terkunci di `handover/state/snapshot-manifest.json` (sha256, size, totalBytes)
dan `handover/plaintext-authorization.json`. Setelah mengubah file di
`handover/state/`, hitung ulang sha256/size file itu di kedua berkas, lalu
jalankan:

```powershell
apps\gld-operator\python-embed\python.exe -B tools\verify_handover.py --repo-root . --static-only
```

Jangan menimpa `plaintext-authorization.json` tanpa persetujuan pemilik, karena
berkas itu adalah izin menyimpan kredensial plaintext. Jika hash berbeda hanya
karena akhir baris, periksa `.gitattributes` (`handover/state/** -text`) dan
`git config core.autocrlf`; jangan edit hash untuk menutupi perbedaan itu.

## Uji PC kosong dengan Windows Sandbox (opsional)

Untuk meniru PC baru tanpa PC kedua: aktifkan Windows Sandbox sekali (PowerShell
sebagai Administrator: `Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All`,
lalu restart). Lalu klik dua kali `tools\sandbox\uji-pc-kosong.wsb`. Sandbox
meng-clone dari GitHub, menjalankan `setup-pc-baru.bat`, dan menulis
`tools\sandbox\log.txt`. Perlu sekitar 10 GB kosong di C:. Sandbox memakai
Git milik PC ini (read-only); Python, Node, dan driver sengaja tidak ada.

## Apa yang dibawa

- `runtime/windows-x64`: Node.js 26.5.0, Node-RED 5.0.1, Aedes, dan modul MySQL.
- `runtime/database-windows-x64`: MariaDB 10.4.32, tanpa data server sumber.
- `drivers/ch340-windows-x64`: paket driver CH340 Windows x64 bertanda tangan.
- `state`: snapshot konfigurasi aktif, profil/flow/credential Node-RED dan
  kunci pembukanya, serta 199 CSV dan 10 ledger JSONL (9 November 2026).
- `deployment.json`: konfigurasi database handover dan port lokal.
- `plaintext-authorization.json`: persetujuan pemilik dan hash berkas
  konfigurasi plaintext yang diizinkan ikut Git.
- Firmware/model final tetap berada di
  `apps/operator-hub/firmware-packages`; referensi koneksi ketiga model berada
  di `apps/gld-operator/workflow-connection-profiles.json`.

AES dan password aktif disertakan **plaintext sesuai instruksi pemilik**.
Siapa pun yang dapat membaca repository/bundle ini dapat membaca kredensialnya.
Jangan membagikan isinya di log atau screenshot.

## Histori dan database

Pencarian pada MySQL/XAMPP lokal, arsip GLD 15 Oktober, dan lokasi backup
umum tidak menemukan database atau dump SQL GLD. Karena itu paket ini bukan
dump database lama. Seluruh histori sensor yang teridentifikasi disalin:
**209 berkas, 256.605 baris**. Ini mencakup 140 CSV sensor unik dari arsip lama;
CSV diagram/esptool dan satu file kosong tidak dimasukkan.
Database handover merekonstruksi CSV/ledger tersebut dengan provenance dan
menyimpan byte asli setiap berkas; pengujian mendapatkan **0 perbedaan byte**.
Impor bersifat idempoten. MySQL sumber pada port 3306 tidak dipakai atau diubah.
Baris lama tersedia di tabel arsip `handover_files` dan `handover_rows`.
Tabel operasional `gld_dataset` mulai kosong dan menerima rekaman baru dari
Node-RED. Karena database GLD lama tidak ditemukan, riwayat arsip belum dapat
dianggap sebagai pemulihan seluruh tabel operasional atau data dashboard lama.

## Port dan penyimpanan lokal

Penggunaan normal: Hub 5173; bridge GLD/CH/Gateway 5174/5273/5373;
Node-RED 1880; MQTT 1884; database handover 33306.
Alamat Hub: `http://127.0.0.1:5173`.

Runtime, database kerja, profil hasil restore dan log disimpan di
`archive/apps/runtime/handover` yang diabaikan Git. Verifikasi memakai salinan
baru di `output/handover-verification/<waktu>/clean-checkout`, port bertambah
10000, dan meninggalkan laporan/diagnostik untuk diperiksa. File sumber tidak
ditimpa. Port yang telah dipakai menyebabkan launcher berhenti; launcher tidak
mengambil alih proses asing.

Folder `tmp/` dan profil browser uji di `output/mockups/` sengaja tidak ikut
Git. Keduanya artefak sementara; profil browser lama memiliki path yang
menyebabkan checkout Windows gagal. Screenshot mockup tetap ikut Git.

Snapshot Git merupakan kondisi saat ekspor, bukan sinkronisasi data langsung.
Rekaman baru setelah snapshot harus diekspor lagi untuk handover berikutnya.
Saat pull versi baru, launcher membuat profil Node-RED berversi dan menjaga
profil serta CSV kerja sebelumnya. Jika konfigurasi lama tidak dapat divalidasi,
launcher berhenti dengan diagnostik tanpa menimpa profil lama.
`tools/handover_snapshot.py export` adalah alat ekspor dari PC sumber dan
memerlukan manifest `--csv-discovery` yang eksplisit dan terkini. Alat ini
tidak diperlukan untuk menjalankan Hub di PC pengganti.

## Bukti dan batas pengujian

Clone langsung dari GitHub pada Windows berhasil, lalu uji stack dari commit clone
lulus 24/24: Hub dan ketiga bridge,
autentikasi MQTT, AES melalui decoder Node-RED, penulisan/pembacaan database,
penulisan CSV, integritas histori, dan penghentian layanan milik pengujian.
Verifier menghapus ketergantungan konfigurasi tersembunyi dari lingkungan PC
pengembang. Semua pemeriksaan wajib harus lulus agar kesimpulannya LULUS.

Informasi Git dan hardware ditampilkan terpisah dari hitungan pemeriksaan
wajib. Snapshot histori 9 November telah di-push dan diuji dari clone langsung
GitHub pada Windows: 24/24, termasuk 209 berkas histori dan 0 beda byte.
Uji source firmware dari clone lulus 22/22. Setiap snapshot baru tetap perlu
push, clone, dan uji ulang. Pengujian ini belum
membuktikan operasi pada PC kedua atau USB/radio fisik di sana. Jalankan
verifier kembali pada PC pengganti dan uji perangkat pada jaringan yang dipakai.

Proses ekspor dan verifikasi handover tidak mengubah firmware, model, NVS,
nulling/binding, atau alur COM/Dataset pada perangkat yang sedang dipakai.

Lihat `status.json`, [tracker terkini](../docs/DATASET-HANDOVER-GOAL-TRACKER.md), dan
[panduan portabilitas GLD](../docs/firmware/gld-pc-portability.md).
Lisensi runtime disertakan pada arsip masing-masing; Node LICENSE berasal dari
tag resmi v26.5.0.
