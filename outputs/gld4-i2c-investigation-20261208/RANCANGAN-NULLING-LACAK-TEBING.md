# Rancangan: nulling GLD4 yang melacak titik naik kurva (knee)

Status: RANCANGAN, belum ada kode. GLD1 read-only. Hanya build kandidat sequential GLD4
(`PGL_GLD4_GLD1_NULLING_TRIAL && PGL_GLD4_SEQUENTIAL_NULLING`) yang berubah.

## 1. Bukti (dari log, bukan dugaan)
Sumber: `controller-seq.log`, `controller-seq2.log`, `controller-seq4.log`, `sweep-mq5-d.log`.

| Fakta | Bukti |
|---|---|
| Kurva DAC -> tegangan mulus dan monoton: datar di baseline, lalu naik ~1 mV per kode DAC di awal | 3 sapuan penuh MQ5, kode 0-4095 |
| Jendela target = baseline + 0,5 x baseline = ~0,6 mV (MQ5), 1,1 mV (MQ2/MQ4), 1,8 mV (MQ7) | `NULLING_BASELINE_DONE` |
| Satu kode DAC di awal kenaikan bisa melompati jendela target | lereng ~1 mV/kode (MQ5), 3-8 mV/kode (MQ7 di kode 1044-1048) |
| Posisi awal kenaikan bergeser naik antar percobaan, dalam detik | MQ5: 629 lalu 717; MQ4: ~910 lalu ~945-960; MQ2: 645 lalu 721-733 |
| Pergeseran hangat lebih lambat | MQ5: 661, 673, 677 pada tiga sapuan berjarak 13 menit |
| Konfirmasi memeriksa hanya binary +/- 5 kode (baseline positif) atau +/- 10 (negatif) | `gld1LegacyConfirm` |
| 13 dari 13 kegagalan konfirmasi (`no_valid_candidate`) di empat log: SEMUA kandidat membaca di bawah target (kurva sudah naik); tidak ada yang di atas | log `NULLING_CONFIRM_STEP`, dihitung dengan skrip |
| MQ7: `ambiguous_crossing` di kode 1046: pembacaan 8,5 mV dan 4,75 mV di kode sama, target 5,3 mV | `NULLING_BIN_STEP` run 4 |

Dugaan, belum terbukti: pergeseran kode awal-naik dalam detik adalah pengendapan termal sensor yang baru
dinyalakan. Rancangan ini tidak bergantung pada dugaan itu; ia hanya mengikuti titik naik yang terukur.

## 2. Perubahan (hanya di jalur trial sequential)

### 2.1 Konfirmasi melacak titik naik
Sekarang: konfirmasi memeriksa `binary +/- side`; bila tidak ada kandidat dengan tegangan >= target, channel gagal.

Usulan: bila jendela itu selesai tanpa kandidat memenuhi syarat:
1. Jika SEMUA kandidat membaca di bawah target (kurva naik): lanjut ke atas, kode `end+1, end+2, ...`
   dengan pembacaan konfirmasi yang sama (gain 64, `CONFIRM_COUNT` rata-rata), terima kode PERTAMA
   yang tegangannya >= target dan >= `minFinalV`. Batas perluasan: 60 kode.
2. Jika SEMUA kandidat membaca di atas target (kurva turun): turun dari `start-1` sampai tegangan < target,
   terima kode terendah yang masih >= target. Batas 60 kode.
3. Campuran (ada kandidat memenuhi): perilaku sekarang, tanpa perubahan.
4. Batas habis tanpa hasil: gagal seperti sekarang (`no_valid_candidate`), lalu retry satu kali yang ada.

Karena kurva monoton, kode pertama yang melewati target adalah yang overshoot-nya terkecil. Overshoot yang
diterima jadi lebih kecil daripada sekarang (MQ135 diterima dengan 20 mV di atas target).

### 2.2 `ambiguous_crossing` tidak langsung gagal
Sekarang: pencarian biner gagal bila tiga pembacaan ulang di kode sama tidak sepakat.
Usulan: bila lebar bracket (high - low) <= 8 kode, keluar dari pencarian biner dengan `outCode = mid` dan
serahkan ke konfirmasi (2.1) yang memindai kode berurutan. Bracket lebih lebar: gagal seperti sekarang.
Log baru: `NULLING_BIN_AMBIGUOUS_TO_CONFIRM`.

### 2.3 Tidak berubah
Gain 64 untuk semua pembacaan nulling; satu retry per channel; terima konfirmasi yang memenuhi syarat tanpa
pembacaan ulang; semua-atau-tidak untuk profil; verifikasi DAC (EEPROM MCP) sebelum simpan; fail-safe
pemulihan profil lama; GLD1 tidak disentuh; syarat `bestCode > 50` tetap.

## 3. Biaya waktu
Tiap kode tambahan ~0,2 s (10 sampel). Terburuk 60 kode = ~12 s per percobaan per sensor; hanya terjadi pada
sensor yang sekarang gagal. Total nulling diperkirakan 3-4 menit (sekarang 3 menit).

## 4. Risiko dan hal yang belum diketahui
1. Titik naik masih bergeser setelah nulling selesai (hangat: ~12 kode per 13 menit pada MQ5; sensor dingin lebih
   cepat). Kode yang menol-kan sensor dingin bisa terlalu rendah saat sensor mapan, sehingga keluaran Running
   bisa lebih tinggi dari target. Perubahan ini TIDAK menyelesaikan itu; hanya membuat nulling berhasil. Perlu
   pengecekan setelah profil tersimpan: bandingkan bacaan Running 10 menit kemudian dengan target.
2. Konfirmasi memperluas ke kode yang belum pernah diuji di pencarian biner. Aman karena DAC ditulis tiap kode
   dan dibatasi 60 kode, tapi menambah penulisan DAC (tiap penulisan melewati TCA).
3. Baseline bergoyang ~1 mV antar sapuan penuh (auto-gain) sedangkan nulling membaca ~1,26 mV stabil; selisih
   gain/offset ini belum ditelusuri.

## 5. Uji
- Uji statis: konfirmasi melacak naik/turun hanya di build SEQUENTIAL; batas 60; aturan terima pertama;
  `ambiguous_crossing` tetap gagal bila bracket > 8; build non-trial identik (hash tidak berubah).
- Uji host (bila ada harness): kurva sintetis monoton dengan knee bergeser antar pembacaan; target dalam satu langkah.
- Build kandidat di stage terisolasi, upload via Hub, nulling terpantau 2 kali, catat waktu dan kode tiap sensor.
- Lulus bila 8/8 dua kali berturut-turut, tanpa gangguan TCA, profil tersimpan hanya bila 8/8 dan 8 DAC terbaca balik.

## 6. Keputusan yang saya butuhkan
1. Setuju konfirmasi memperluas pencarian sampai 60 kode ke arah kurva (2.1)? Ini mengubah aturan "konfirmasi
   hanya binary +/- 5/10".
2. Setuju `ambiguous_crossing` dengan bracket <= 8 diserahkan ke konfirmasi (2.2)?
3. Batas 60 kode dan bracket 8: setuju, atau ada angka lain?

## 7. Masalah terpisah yang ditemukan (di luar rancangan ini)
- `CANCEL_FULLSCALE_SWEEP` saat sapuan berjalan membuat board panic (stack canary di `loopTask`).
- Bus I2C (TCA, SHT40, PCF) tidak ACK bersamaan pada dua kejadian (setelah panic-reboot; sesaat di awal sapuan 2).
- Sapuan meninggalkan DAC di kode 4095 (nilai restore yang tercatat).
