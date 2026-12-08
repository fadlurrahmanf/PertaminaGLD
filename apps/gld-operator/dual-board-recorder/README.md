# Perekam percobaan dua board GLD

Perekam ini terpisah dari alur Dataset Operator Hub dan menggunakan dua port
USB. Firmware harus menyediakan `GET_TELEMETRY` dengan `environment` SHT40;
dukungan harus dibuktikan pada kedua board sebelum dipakai untuk studi.

1. Hubungkan kedua board dengan USB dan catu sesuai perangkat. Di Operator Hub,
   putuskan koneksi COM yang hendak dipakai di sini.
2. Jalankan `run-dual-board.bat`; biarkan jendela tersebut terbuka.
3. Buka browser ke `http://127.0.0.1:5186/`, pilih port board dalam dan luar,
   lalu pilih interval dan Mulai rekam.
4. Periksa kedua status SHT40 dan data yang bertambah. Tekan Stop sebelum
   menutup perekam. Lokasi CSV terlihat di halaman; setiap rekaman membuat
   file baru di folder `output`.

Dalam mode uji, perekam mengirim perintah `SET_SENSOR_POWER_JSON` hanya kepada
board dalam: matikan semua MQ, rekam suhu/RH selama 10 menit setelah konfirmasi,
nyalakan MQ, tunggu delapan status Stabil, dan rekam satu jam lagi. Board luar
hanya dibaca. Board dalam memerlukan firmware studi khusus. Board luar dapat
memakai firmware studi, atau pilihan eksplisit **GLD2 0.8.30 terpasang** jika
operator telah menyetujui penggunaan firmware itu. Perekam tidak menjalankan
Dataset atau mengubah profil nulling/NVS. Jika konfirmasi
power tidak diterima, perekaman berhenti; perintah tidak diulang otomatis.

CSV berisi waktu UTC terpisah masing-masing board, selisih waktu respons,
uptime, suhu/RH, MQ board dalam, gain/status ADC, status fan, fase dan status
validitas. Nilai kosong tidak diisi ulang. Kegagalan, reboot, SHT40 usang dan
perintah power dicatat pada sidecar `.events.jsonl`. Jika salah satu COM gagal,
rekaman berhenti, data sebelumnya dipertahankan, dan pembacaan terakhir board
yang masih menjawab tetap ditulis sebagai baris parsial.

Fase uji hanya menerima status power bila readback pin PCF valid, berusia
maksimal 3 detik, dan mask sesuai dengan status delapan channel. Kolom
`pcf_readback_valid`, `pcf_readback_mask`, dan `pcf_readback_age_ms` disimpan
di CSV. Readback PCF adalah pembacaan level pin kontrol, **bukan pengukuran
tegangan 5 V aktual** pada sensor.

Pada pilihan GLD2 terpasang, perekam membaca `GET_INFO` untuk memastikan
identitas GLD2 dan versi 0.8.30, lalu `GET_STATUS` setiap 5 detik untuk
memeriksa laporan catu 24 V. CSV menyimpan sumber dan usia laporan terakhir;
nilai itu adalah status dari firmware, bukan pengukuran tegangan analog, dan
perubahan antar-poll dapat terlambat terdeteksi. Nilai SHT40 tetap harus valid
dan segar. Hanya perintah baca yang dikirim ke board luar.

Interval standar 0,5 detik adalah polling snapshot terbaru, bukan antrean
Dataset. **Tidak ada jaminan setiap scan firmware terekam**: periksa kolom
`scan_baru`, `mq_jeda_scan_ms` dan tampilan penghitung jeda serta snapshot
tidak baru. Kedua board tidak dibaca pada waktu yang persis sama; selisih waktu
diukur dari penerimaan pada komputer, bukan dari waktu konversi sensor.

Uji pada dua perangkat fisik masih diperlukan. SHT40 pembanding harus dipasang
di luar casing dan tidak terkena langsung panas casing atau hembusan kipas.
