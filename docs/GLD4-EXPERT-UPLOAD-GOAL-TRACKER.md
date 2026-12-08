# Upload GLD4 melalui Expert Hub

Target: firmware GLD4 Model 1 berhasil diunggah melalui Expert Hub ke COM7. Versi, model dan ID perangkat dibaca ulang setelah reboot. NVS dipertahankan.

Last tracker heartbeat: 2026-11-25 15:23:19 Asia/Jakarta
Last evidence update: 2026-11-25 15:23:19 Asia/Jakarta

## Progress dashboard

| Lingkup | Bobot | Progress | Status | Bukti penutupan |
|---|---:|---:|---|---|
| **Tujuan** | **100%** | **100%** | Selesai | Flash dan pembacaan ulang berhasil dari Expert Hub. |
| 1. Diagnosis | 30% | 100% | Terverifikasi | Titik kegagalan Expert dibuktikan lewat log browser dan uji ROM. |
| 2. Jalur pemulihan Expert | 30% | 100% | Terverifikasi | Jalur pemulihan aman dan uji regresi lulus. |
| 3. Bukti perangkat | 40% | 100% | Terverifikasi | Verifikasi penulisan dan pembacaan ulang. |

Perhitungan: 30% × 100% + 30% × 100% + 40% × 100% = 100%.

| ID | Pekerjaan | Progress | Status | Bukti berikutnya | Pembaruan |
|---|---|---:|---|---|---|
| 1.1 | Verifikasi status COM7 dan Expert | 100% | Terverifikasi | Diagnosis kegagalan upload diperoleh | Log Expert 14:51 menunjukkan COM terputus di Windows dan percobaan lain mencapai ROM serta mulai menulis sebelum paket serial rusak. |
| 2.1 | Validasi pemulihan khusus GLD4 | 100% | Terverifikasi | Expert mencapai 100% | Uji alur Expert, 30 CJS, 15 admission, 9 Simple, 6 uploader dan 4 paket lulus. |
| 3.1 | Upload dan verifikasi GLD4 Model 1 | 100% | Terverifikasi | Hash flash cocok dan respons setelah reboot cocok | COM7, ID 1001, versi 0.8.30-gld4.1, Model 1 dan profil nulling 1. |

## Kendala

| ID | Status | Bukti | Syarat penutupan |
|---|---|---|---|
| EXP-1 | Solved | Expert menjalankan pemulihan dari dialog GLD4 dengan target COM7. Polling dan reconnect otomatis ditahan selama upload. | Expert memulai upload dan mengonfirmasi sesi COM. |
| EXP-2 | Solved | Pemulihan per 64 KiB melanjutkan penulisan setelah respons rusak. Hash seluruh aplikasi dan pembacaan ulang cocok. | Expert menampilkan 100% dan NVS dipertahankan. |

Pekerjaan selesai. Upload fisik Expert terverifikasi. Sumber gangguan serial belum diisolasi dan tidak menghalangi upload yang diuji.

- 2026-11-25 14:54:37 Asia/Jakarta. Heartbeat SLA breach (125 detik). Pemeriksaan browser mengembalikan log serial yang panjang.

- 2026-11-25 14:56:24 Asia/Jakarta. Read-only flash_id pada 57.600 baud berhasil mendeteksi flash 16 MB (ID 46:4018). ROM dipertahankan tanpa menulis flash.

- 2026-11-25 15:01:51 Asia/Jakarta. Pembacaan 4 KB tabel partisi lulus pada 57600 dan 115200 dengan flash 16 MB. NVS 0x9000–0xDFFF, app0 0x10000 berukuran 0x640000. Beberapa tes sinkronisasi tanpa auto-reset gagal dengan kepala paket rusak. Percobaan tulis terkompresi belum dimulai.
- 2026-11-25 15:01:51 Asia/Jakarta. Heartbeat SLA breach (328 detik). Diagnosis beberapa opsi komunikasi serial dan sumber uploader.

- 2026-11-25 15:04:58 Asia/Jakarta. Uji UI Expert dan retry esptool lulus. Versi UI menahan polling/reconnect saat jalur GLD4 aktif. Wrapper ROM GLD4 mengaktifkan kompresi dan menetapkan 16 MB.
- 2026-11-25 15:04:58 Asia/Jakarta. Heartbeat SLA breach (187 detik). Perubahan sumber dan pengujian fokus berjalan di antara pembaruan.

- 2026-11-25 15:09:47 Asia/Jakarta. Expert di Chrome berhenti merespons saat log reset menyembur. Render log dirangkum tiap 100 ms dan setiap baris tetap disimpan.
- 2026-11-25 15:09:47 Asia/Jakarta. Heartbeat SLA breach (289 detik). Chrome tidak merespons selama pemeriksaan boot log dan dialog.

- 2026-11-25 15:11:54 Asia/Jakarta. Expert responsif saat log boot berulang, GLD4 Model 1 dengan Reset NVS mati dipilih. Pemulihan dikonfirmasi untuk COM7 dan penulisan ROM terkompresi benar-benar mencapai 5%.
- 2026-11-25 15:11:54 Asia/Jakarta. Heartbeat SLA breach (127 detik). Pemuatan dan konfirmasi Expert.

- 2026-11-25 15:14:00 Asia/Jakarta. Percobaan Expert terkompresi berhenti di 19% akibat respons paket serial tidak valid. Proses penulis telah selesai. Target penulisan tetap app0 dan NVS dipertahankan.
- 2026-11-25 15:14:00 Asia/Jakarta. Heartbeat SLA breach (126 detik). Verifikasi kegagalan transaksi dan desain pemulihan segmen.

- 2026-11-25 15:15:46 Asia/Jakarta. Enam tes uploader dan empat tes kontrak paket lulus. Penulisan memverifikasi tabel partisi live, tidak menulis NVS, memeriksa digest per 64 KiB, mencocokkan MAC sebelum retry, dan memeriksa seluruh app setelahnya.
- 2026-11-25 15:15:46 Asia/Jakarta. Heartbeat SLA breach (107 detik). Implementasi dan uji segmen.

- 2026-11-25 15:16:32 Asia/Jakarta. Jalur Expert 64 KiB pertama terverifikasi sampai 28%. Proses penulis masih berlangsung sewaktu diamati.

- 2026-11-25 15:17:16 Asia/Jakarta. Expert mencapai 39%. Sambungan ROM kembali setelah respons rusak, MAC cocok, lalu dua segmen berturut-turut diverifikasi. Regresi 30 CJS, 15 admission, dan 9 Simple Hub lulus.

- 2026-11-25 15:18:44 Asia/Jakarta. Expert mencapai 62% dari penulisan yang sama. Segmen-segmen yang gagal dibaca ulang dan dilanjutkan setelah koneksi ke MAC yang sama.
- 2026-11-25 15:18:44 Asia/Jakarta. Heartbeat SLA breach (89 detik). Pemantauan browser dan peningkatan progres fisik.

- 2026-11-25 15:19:47 Asia/Jakarta. Expert sudah memverifikasi segmen sampai 85%. Bukti yang masih kurang adalah hash seluruh aplikasi dan balasan identitas setelah reboot.
- 2026-11-25 15:19:47 Asia/Jakarta. Heartbeat SLA breach (63 detik). Pemantauan progres fisik Expert.

- 2026-11-25 15:21:28 Asia/Jakarta. Expert menerima exit code 0 dan hash seluruh app 1.154.272 byte cocok. GLD_INFO menunjukkan ID 1001 dan versi 0.8.30-gld4.1. GLD_STATUS mengonfirmasi catu 24 V dan profil nulling 1. Tantangan nonce pertama timeout saat delapan jalur sensor masih dipindai. Expert kini mengulang hanya ketika timeout dan hanya pada sesi serial yang sama.

- 2026-11-25 15:23:19 Asia/Jakarta. Expert menampilkan 100% dan status Firmware kandidat terverifikasi pada COM7 untuk GLD 1001. ROM memverifikasi hash 1.154.272 byte. Setelah reboot, tantangan nonce cocok dengan Model 1 cnn-dualbranch-board-1-2class-v2 dan versi 0.8.30-gld4.1. GET_STATUS mengonfirmasi profil nulling 1 dalam mode 24 V. Uji akhir memakai paket yang sudah cocok di flash, sehingga segmen yang sudah cocok dilewati.

