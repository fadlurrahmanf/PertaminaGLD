# Studi awal waktu siklus GLD4

Tanggal: 25 November 2026, Asia/Jakarta

## Kesimpulan

Hasil ini adalah studi awal, bukan validasi operasional deteksi gas. Perangkat GLD 1001 mode 24 V diamati melalui Operator Hub Chrome pada COM7. NVS, profil nulling, dan firmware tidak diubah selama studi.

## Perilaku sekarang

- Awal siklus setiap 180 detik; pemanasan tetap 30 detik.
- Kipas menyala langsung menjelang pembacaan, belum ada jeda 5 detik.
- Sepuluh scan digunakan untuk moving average per sensor; interval nominal 500 ms. Scan pertama dapat segera dimulai sehingga rentang waktu tidak tepat dijamin 5 detik.
- Model 1, 2, dan 3 menerima delapan nilai ADC dan tujuh fitur turunan, bukan deret 10 sampel sebagai input. Menambah jumlah scan tidak otomatis menambah panjang input model; jendela moving average saat ini 10.
- Dua siklus sebelumnya memperlihatkan pembacaan valid dan pengiriman LoRa lokal PASS berjarak 180 detik. Penerimaan di tujuan belum dibuktikan. Siklus awal pernah fault, penyebab belum teridentifikasi.

## Bukti satu menit

Rekaman uji sebelumnya dataset-GLD-1001-20261125-201747-b893248a.csv: 120/120 baris direkonsiliasi dan semua berisi suhu serta kelembapan. Rata-rata 10 sampel pertama dibanding 10 terakhir: MQ3 0,02836 V menjadi 0,01814 V; SHT40 51,53 °C menjadi 52,57 °C dan RH 26,00% menjadi 24,55%. Data ini mulai setelah GLD siap dalam mode Dataset dengan sensor sudah menyala; bukan pengukuran dari start dingin dan tidak membuktikan kapan sensor stabil. SHT40 mengukur lingkungan di lokasinya, bukan suhu elemen heater MQ.

## Kandidat untuk diuji, bukan setelan tervalidasi

1. Warmup 60 detik sebagai satu titik pembanding 30, 60, 90 dan 120 detik. Tidak ada bukti bahwa 60 detik memenuhi syarat siap; pakai kriteria stabilitas terukur dan batasi waktu/nyatakan fault jika belum tercapai.
2. Jeda fan 5 detik sebagai kandidat yang sudah disetujui dalam diskusi; belum diterapkan, tidak membuktikan waktu pergantian udara.
3. Pertahankan 10 scan nominal 500 ms dalam pembandingan awal untuk menjaga preprocessing model. Kumpulkan deret tambahan saat studi, analisis jendela 10/20/30 scan dan perubahan temporal, tetapi menambah scan atau moving average produksi memerlukan pengujian terpisah dengan ketiga model.
4. Pertahankan interval 180 detik selama uji; membandingkan 120/180/300 detik memerlukan pemulihan termal dan uji repetisi. Sinyal gas yang muncul tepat setelah pengambilan dapat menunggu hampir satu periode berikutnya ditambah waktu pemeriksaan/sampling sampai pengiriman; tidak ada jaminan deteksi selama OFF.
5. Uji start dingin dan berulang: kumpulkan data delapan sensor dari daya ON selama beberapa menit, serta SHT40; bandingkan per waktu terhadap referensi dan kriteria kestabilan yang disetujui, catat waktu ON/OFF fan dan power, kemudian ulangi setidaknya tiga kali pada tiap jeda OFF. Uji gas terkontrol dan penerimaan LoRa tujuan diperlukan untuk mengesahkan performa.

## Referensi sensor

Winsen MQ-2 dan MQ-8 mencantumkan preheat setidaknya 48 jam pada kondisi pengujian. Ini tidak boleh disamakan dengan kewajiban 48 jam pada setiap siklus; data tersebut juga tidak membuktikan 30 atau 60 detik pasca OFF memadai. Verifikasi jenis dan pabrikan komponen GLD4 sebelum menggeneralisasi.

- https://www.winsen-sensor.com/d/files/manual/mq-2.pdf
- https://www.winsen-sensor.com/d/files/PDF/Semiconductor%20Gas%20Sensor/MQ-8%20%28Ver1.4%29%20-%20Manual.pdf

## Hasil pengujian fisik COM7 — 25 November 2026

Firmware uji sementara `0.8.30-gld4-timing-study1` menjalankan 30 → 60 → 90 detik sebanyak tiga putaran dengan periode 180 detik, fan tanpa jeda, dan 10 pembacaan. Tiap baris adalah rata-rata 10 scan per kanal. Semua 9 siklus melaporkan `allValid=1`, `inferenceValid=1`, SHT40 valid dan `GLD_LORA_TX_RESULT=PASS`; penerimaan pada penerima tidak diuji. Semua hasil Model 1 LPG 99%, alarm aktif; kondisi gas tidak diverifikasi. Firmware kandidat uji tidak boleh dianggap firmware produksi.

Perbandingan di bawah memakai rata-rata **dua putaran terakhir**; putaran pertama dipisahkan karena mengikuti reboot dan kondisi termalnya berbeda. Satuan mV, pembulatan 0,01 mV.

| Sensor | 30 detik | 60 detik | 90 detik |
|---|---:|---:|---:|
| MQ8 | 147,57 | 135,56 | 116,93 |
| MQ135 | 211,48 | 171,88 | 133,85 |
| MQ3 | 0,88 | 1,80 | 1,20 |
| MQ5 | 84,01 | 46,05 | 44,38 |
| MQ4 | 109,83 | 125,31 | 142,91 |
| MQ7 | 100,30 | 77,16 | 66,75 |
| MQ6 | 331,53 | 295,36 | 297,92 |
| MQ2 | 390,61 | 336,95 | 283,26 |

SHT40 pada dua putaran terakhir berkisar 45,743–47,626 °C dan 25,010–27,351% RH; awal rangkaian 40,053 °C / 34,248% RH. Karena urutan selalu 30→60→90 dan periode awal tetap 180 detik, lama OFF berubah sesuai waktu pemanasan serta pengaruh waktu/lingkungan tidak terpisah. Nilai yang mendekati 60 dan 90 pada sebagian kanal bukan bukti plateau atau kemampuan deteksi. Sampel adalah satu rata-rata tiap siklus, bukan kurva sepanjang pemanasan. Rekomendasi: 60 detik kandidat kompromi untuk pengujian berikutnya, bukan setelan terverifikasi; 90 detik tetap kandidat jika pengukuran kurva dan uji gas mendukung. Jangan menyatakan salah satu sudah cukup untuk aplikasi keselamatan. Uji durasi OFF tetap / urutan diacak, ulangi kurva pemanasan, latensi dan uji paparan terkontrol untuk setiap model. Jeda kipas 5 detik belum diterapkan pada rangkaian ini.

Data per siklus: [GLD4-TIMING-TRIAL-20261125.csv](GLD4-TIMING-TRIAL-20261125.csv).

## Uji lanjutan dengan OFF konstan: 25 November 2026

GLD4 Model 1, COM7, catu 24 V. Firmware sementara melakukan sembilan siklus 60 → 90 → 120 detik ×3; waktu dari power OFF ke awal verifikasi DAC berikutnya 150 detik, ditambah sekitar 4 detik sampai power ON. Tidak ada jeda kipas, 10 scan pada interval 500 ms. Siklus pertama setelah boot tidak memiliki OFF terkendali dan dikecualikan dari analisis utama. Semua 9 scan menunjukkan allValid=1, primed=1, inferenceValid=1, SHT40 valid, dan TX lokal ok=1. Penerimaan di sisi penerima dan paparan gas terkontrol tidak diuji. Model melaporkan LPG 99% dan alarm aktif pada seluruh siklus; ini hasil inferensi, bukan verifikasi bahwa gas hadir.

Siklus 4–9 memiliki OFF setara dan menunjukkan kondisi SHT40 47,292–49,033 °C / 23,290–25,147% RH. Angka SHT40 bukan suhu heater. Berikut rata-rata dua putaran terakhir (satuan volt; 60 s siklus 4/7, 90 s 5/8, 120 s 6/9):

| Sensor | 60 detik | 90 detik | 120 detik |
|---|---:|---:|---:|
| MQ8 | 0,112314 | 0,103550 | 0,094804 |
| MQ135 | 0,142993 | 0,122507 | 0,106710 |
| MQ3 | 0,001028 | 0,001863 | 0,001235 |
| MQ5 | 0,044523 | 0,038861 | 0,043244 |
| MQ4 | 0,128310 | 0,138173 | 0,149954 |
| MQ7 | 0,061159 | 0,055103 | 0,050831 |
| MQ6 | 0,295623 | 0,292260 | 0,296262 |
| MQ2 | 0,280206 | 0,246151 | 0,221836 |

Pembacaan beberapa sensor masih berbeda nyata dari 60 ke 90 dan dari 90 ke 120 detik. Pengulangan yang sedikit, urutan tetap, drift serta suhu/RH yang berubah membatasi atribusi. Rata-rata akhir saja tidak membuktikan stabilitas, respons gas, atau keunggulan 60, 90 maupun 120 detik. Rekam kurva selama pemanasan dan bandingkan plateau per sensor; validasi respons gas dan model terpisah sebelum menetapkan durasi. Penambahan waktu juga menunda transmit: pada rangkaian ini jarak awal-ke-awal mendekati 219/249/279 detik, karena OFF disamakan 150 detik, bukan setting operasi final.
