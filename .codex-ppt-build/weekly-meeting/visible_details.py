from pathlib import Path
p=Path('D:/Github/PertaminaGLD/.codex-ppt-build/weekly-meeting/visual.mjs')
s=p.read_text(encoding='utf-8-sig')
changes={
 'Status sistem dan kebutuhan komponen':'Jaringan, gateway, integrasi dan komponen',
 'Terhubung ke jaringan lokal.\\nUji keamanan selanjutnya.':'Router TP-LINK TL-WR820N\\nSistem sudah terhubung\\nUji keamanan masih diperlukan',
 'Aplikasi frontend\\nMenunggu integrasi data':'Aplikasi frontend membutuhkan\\nintegrasi dan pengujian data.',
 'Gateway sebagai root.\\nCH tersebar pada dua lapisan.':'Gateway sebagai root.\\nCH terhubung langsung atau\\nmelalui CH lain (dua lapisan).',
 '1 dari 4 CH masih pending\\npada screenshot.':'3 CH terlihat pada topologi.\\nIndikator: 1 dari 4 CH pending\\nsaat screenshot diambil.',
 'Biru: konektor Wi-Fi 2,4 GHz ESP32':'Biru: konektor Wi-Fi 2,4 GHz\\npada modul ESP32.',
 'Merah: LoRa STAR tidak disambung':'Merah: LoRa STAR tidak digunakan\\nuntuk fungsi gateway.',
 'Kabel antena Wi-Fi keluar melalui\\nposisi port LoRa STAR pada casing':'Kabel antena Wi-Fi keluar melalui\\nposisi port LoRa STAR pada casing.\\nKebutuhan: 1 antena untuk 1 GW.',
 'Node Besar V2 · adaptor 5 V via micro-USB\\n12 hari tanpa masalah':'Node Besar V2 · adaptor 5 V via micro-USB\\n12 hari beroperasi tanpa masalah',
 'Merah: port LoRa STAR':'Port LoRa STAR tidak digunakan',
 'Posisi port direncanakan untuk\\njalur keluar antena Wi-Fi.':'Port yang ditandai merah berada\\ndi bagian atas casing.\\n\\nPosisinya direncanakan sebagai\\njalur keluar antena Wi-Fi 2,4 GHz.',
 'Uji 10 W: baterai masih defisit\\nOpsi 12 W: hitung kebutuhan daya':'Uji 10 W: baterai masih defisit.\\n12 W / 6 V: opsi pengadaan.\\nHitung kebutuhan energi dahulu.',
 'Lubang tengah untuk jalur kabel\\nCelah di sekitar kabel: gland atau sealant?':'Lubang tengah adalah jalur kabel. Kabel lebih kecil dari lubang.\\nUkur diameter dan pilih gland atau sealant untuk menutup celah.',
 'Dataset: MySQL / CSV':'Penyimpanan dataset: MySQL / CSV',
 'Integrasi: konfirmasi API, format data, dan pembaruan':'Frontend belum terintegrasi. Sepakati API, format dan pembaruan data.',
 'Uji keamanan router. Bahas API aplikasi frontend.':'Uji keamanan jaringan. Sepakati API, format dan pembaruan data frontend.',
 'Siapkan antena 2,4 GHz dan uji jangkauan 1 gateway.':'Siapkan 1 antena Wi-Fi 2,4 GHz dan uji jangkauan pada posisi gateway.',
 'Hitung kapasitas panel. Ukur lubang dan kabel CH kecil / besar.':'Hitung kebutuhan panel. Ukur lubang dan kabel CH kecil / besar; pilih sealing.',
 'Laporan_Weekly_Meeting_GLD_Detail.pptx':'Laporan_Weekly_Meeting_GLD_Detail_Slide.pptx',
 'visual-validation-detail.json':'visual-validation-detail-slide.json',
}
for old,new in changes.items():
 if old not in s: raise ValueError(old)
 s=s.replace(old,new)
start=s.index('const presenterNotes = ')
end=s.index('for(let i=0;i<p.slides.items.length;i++){let blob=',start)
s=s[:start]+s[end:]
p.write_text(s,encoding='utf-8')
