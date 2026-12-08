from pathlib import Path
p=Path('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/visual.mjs')
s=p.read_text(encoding='utf-8-sig')
changes={
 'Frontend Kak Farhan':'Aplikasi frontend',
 'Bahas API dengan Kak Farhan.':'Bahas API aplikasi frontend.',
 'Terhubung.\\nUji keamanan menyusul.':'Terhubung ke jaringan lokal.\\nUji keamanan selanjutnya.',
 'CH pada dua lapisan':'Gateway sebagai root.\\nCH tersebar pada dua lapisan.',
 '1 dari 4 CH pending':'1 dari 4 CH masih pending\\npada screenshot.',
 'Biru: antena Wi-Fi 2,4 GHz':'Biru: konektor Wi-Fi 2,4 GHz ESP32',
 'Merah: LoRa STAR tidak digunakan':'Merah: LoRa STAR tidak disambung',
 'Kabel Wi-Fi melalui lubang port LoRa STAR':'Kabel antena Wi-Fi keluar melalui\\nposisi port LoRa STAR pada casing',
 'Node Besar V2 · adaptor 5 V\\n12 hari tanpa masalah':'Node Besar V2 · adaptor 5 V via micro-USB\\n12 hari tanpa masalah',
 'Jalur antena Wi-Fi gateway':'Posisi port direncanakan untuk\\njalur keluar antena Wi-Fi.',
 '10 W: baterai defisit\\n12 W: hitung kebutuhan daya':'Uji 10 W: baterai masih defisit\\nOpsi 12 W: hitung kebutuhan daya',
 'Lubang tengah untuk kabel\\nCelah: gland atau sealant?':'Lubang tengah untuk jalur kabel\\nCelah di sekitar kabel: gland atau sealant?',
 'Integrasi frontend: API dan format data perlu dikonfirmasi':'Integrasi: konfirmasi API, format data, dan pembaruan',
 'Siapkan antena 2,4 GHz untuk 1 gateway.':'Siapkan antena 2,4 GHz dan uji jangkauan 1 gateway.',
 'Hitung panel. Ukur kabel dan lubang CH. Pilih gland atau sealant.':'Hitung kapasitas panel. Ukur lubang dan kabel CH kecil / besar.',
 'Laporan_Weekly_Meeting_GLD_Visual_Integrasi_v2.pptx':'Laporan_Weekly_Meeting_GLD_Detail.pptx',
 'visual-validation-integrasi-v2.json':'visual-validation-detail.json'
}
for old,new in changes.items():
 if old not in s: raise ValueError(old)
 s=s.replace(old,new)
notes=[
 'Laporan mingguan membahas jaringan lokal, operasi gateway, rencana antena Wi-Fi, panel surya, kebutuhan sealing casing, dan rencana integrasi aplikasi frontend.',
 'Sistem sudah terhubung ke jaringan lokal melalui router TP-LINK. Screenshot menunjukkan koneksi Wi-Fi komputer. Uji keamanan jaringan menjadi tindak lanjut. Integrasi data dengan aplikasi frontend masih perlu dibahas.',
 'Screenshot topologi terbaru menunjukkan gateway sebagai root dan CH pada dua lapisan. Indikator di layar menunjukkan satu CH pending dari empat CH saat screenshot diambil; status ini adalah kondisi sesaat.',
 'Gateway menggunakan Node Besar V2 dan catu 5 V dari adaptor melalui micro-USB. Dilaporkan tidak ada masalah selama 12 hari sejak pergantian node. Konektor bertanda biru untuk antena Wi-Fi 2,4 GHz pada ESP32; LoRa STAR bertanda merah tidak disambungkan.',
 'Port LoRa STAR pada bagian atas casing ditandai merah. Posisi port yang tidak digunakan direncanakan sebagai jalur keluar kabel antena Wi-Fi untuk satu gateway. Detail pemasangan dan ketahanan casing perlu diperiksa.',
 'Panel surya 10 W sebelumnya diuji namun baterai masih mengalami defisit. Panel 12 W / 6 V adalah opsi pengadaan pengganti panel yang sebelumnya dipasang paralel. Perhitungan kebutuhan energi dan kecocokan pengisian akan dilakukan; kecukupan 12 W belum dipastikan. QR menuju produk yang diberikan.',
 'Foto menunjukkan gateway dan router TP-LINK TL-WR820N yang sedang terpasang. Foto label belakang router tidak ditampilkan karena memuat informasi akses jaringan.',
 'Lubang tengah bagian bawah casing direncanakan sebagai jalur kabel. Karena kabel lebih kecil dari lubang, terdapat celah yang perlu ditutup. Ukur lubang dan diameter kabel CH kecil dan CH besar; diskusikan pemilihan gland atau sealant.',
 'Berdasarkan dokumentasi proyek, gateway mengirim data melalui MQTT pada jaringan ke Node-RED. MySQL dan CSV tersedia untuk alur pencatatan dataset, dan tidak otomatis mewakili penyimpanan semua data operasional. Integrasi aplikasi frontend dimungkinkan lewat antarmuka data, namun teknologi frontend, format, metode akses, otorisasi, dan pembaruan data masih harus disepakati serta diuji.',
 'Tindak lanjut: uji keamanan jaringan; sepakati dan uji antarmuka data frontend; siapkan antena Wi-Fi untuk satu gateway; hitung kebutuhan panel surya; ukur kabel serta lubang CH kecil dan besar, lalu pilih gland atau sealant.'
]
import json
insertion='const presenterNotes = '+json.dumps(notes,ensure_ascii=False)+';\nfor (let i=0;i<presenterNotes.length;i++) p.slides.items[i].speakerNotes.text = presenterNotes[i];\n'
needle='for(let i=0;i<p.slides.items.length;i++){let blob='
if needle not in s: raise ValueError('missing export loop')
s=s.replace(needle,insertion+needle)
p.write_text(s,encoding='utf-8')
