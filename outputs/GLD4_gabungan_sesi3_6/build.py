import csv, math, os, statistics, sys
from collections import deque
from datetime import datetime
import xlsxwriter

ROOT=r'D:\Github\PertaminaGLD'
sources={
3:[os.path.join(ROOT,r'apps\gld-operator\dual-board-recorder\output\dua_board_20261202_224746_65a847.csv')],
4:[r'C:\Users\MSI\Documents\GLD4_Rekaman_20261203\GLD4_ulang_20261203.csv'],
5:[os.path.join(ROOT,r'outputs\GLD4_pendinginan_20261203\data_mentah.csv')],
6:[os.path.join(ROOT,r'outputs\GLD4_uji_20261203\data_bagian1.csv'),os.path.join(ROOT,r'outputs\GLD4_uji_20261203\data_bagian2.csv')],
}
out=os.path.join(ROOT,r'outputs\GLD4_gabungan_sesi3_6\GLD4_Gabungan_Sesi3_6_Durasi.xlsx')
mq=['MQ8','MQ135','MQ3','MQ5','MQ4','MQ7','MQ6','MQ2']
cols=[n+'_V' for n in mq]+['dalam_suhu_C','luar_suhu_C','dalam_RH_pct','luar_RH_pct']
labels=mq+['Suhu dalam (°C)','Suhu luar (°C)','RH dalam (%)','RH luar (%)']
colors=['#0070C0','#C65911','#548235','#7030A0','#C00000','#00A6A6','#BF9000','#365F91']
def number(x):
    try:
        x=float(x)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError): return None
def stamp(x): return datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
def read_sources(paths):
    result=[]; headers=[]
    for p in paths:
        with open(p,encoding='utf-8-sig',newline='') as f:
            r=csv.DictReader(f)
            for h in r.fieldnames:
                if h not in headers: headers.append(h)
            result.extend(r)
    return headers,result
def val(row,key):
    v=number(row.get(key,''))
    if key.endswith('_V'):
        ok=row.get('valid_'+key[:-2],'')
        if str(ok).lower()=='false': return None
    return v
book=xlsxwriter.Workbook(out,{'constant_memory':True,'tmpdir':os.path.dirname(out),'strings_to_formulas':False,'nan_inf_to_errors':True})
title=book.add_format({'bold':True,'font_size':16,'font_color':'#17364D'})
head=book.add_format({'bold':True,'bg_color':'#233B50','font_color':'white','border':1})
sub=book.add_format({'bold':True,'bg_color':'#E8F1F5','font_color':'#17364D'})
numfmt=book.add_format({'num_format':'0.0000'})
summary=book.add_worksheet('Ringkasan'); summary.set_column('A:A',3);summary.set_column('B:B',20);summary.set_column('C:C',80)
summary.write('B2','GLD4 — Gabungan sesi 3–6',title)
summary.write('B4','Empat sesi berbeda; semua grafik berurutan pada satu tab Grafik. Data mentah dipisahkan per sesi.')
summary.write('B5','Titik grafik: sampel terakhir tiap 5 detik; moving average memakai seluruh data valid dalam 60 detik sebelumnya.')
summary.write('B6','Kolom waktu ditampilkan sebagai detik relatif; sumbu grafik dalam menit sejak awal masing-masing sesi.')
summary.write('B7','Nilai kosong tidak direka. Moving average direset saat terjadi jeda data > 1,5 detik.')
summary.write('B8','Sesi 5: hanya pendinginan, sensor MQ mati, casing dibuka pada waktu yang tidak dicatat.')
summary.write('B9','Sesi 6: casing terbuka lalu tertutup, MQ kemudian menyala; terdapat jeda 22,106 detik saat pergantian perekam.')
summary.write_row('B11',['Sesi','Kondisi / data'],head)
descs={3:'Dua GLD: pendinginan dan pemanasan',4:'Uji ulang dua GLD: pendinginan dan pemanasan; berhenti atas permintaan',5:'Pendinginan saja; MQ mati; casing dibuka',6:'Casing terbuka lalu tertutup, MQ ON; dua bagian dengan jeda 22,106 detik'}
for i in (3,4,5,6): summary.write_row(i+9,1,[i,descs[i]])
summary.write('B17','Urutan kejadian per sesi',title)
summary.write_row('B19',['Sesi','Urutan berdasarkan catatan'],head)
chronology={
3:'MQ mati sekitar 10 menit; MQ dinyalakan; status stabil sekitar 6 detik kemudian menurut perekam; rekam dilanjutkan 1 jam.',
4:'MQ mati sekitar 16 menit; MQ dinyalakan; status stabil sekitar 6 detik kemudian menurut perekam; rekam sekitar 31 menit lalu dihentikan.',
5:'MQ mati sepanjang pendinginan sekitar 1 jam 11 menit. Casing dibuka selama rekaman; titik pembukaan tidak dicatat.',
6:'Casing terbuka minimal 10 menit; dilanjutkan kondisi tertutup minimal 10 menit; MQ menyala sekitar 3 jam 6 menit sampai stop. Perekam menyatakan stabil sekitar 6 detik setelah ON; ada jeda data 22,106 detik.',
}
for i in (3,4,5,6): summary.write_row(17+i,1,[i,chronology[i]])
summary.write('B25','Status stabil adalah indikator arah pada perekam, bukan bukti suhu stabil atau pembacaan langsung tabel Expert.')
summary.freeze_panes(11,0)

gs=book.add_worksheet('Grafik'); gs.hide_gridlines(2);gs.set_column('A:A',2);gs.set_column('B:AH',11)
gs.write('B2','Grafik gabungan — sesi 3 sampai 6',title)
gs.write('B3','Setiap sesi: MQ gabungan, suhu dan RH berdampingan; baris berikutnya moving average 60 detik.')

for sn,paths in sources.items():
    headers,rows=read_sources(paths)
    t0=stamp(rows[0]['waktu_utc'])
    raw=book.add_worksheet(f'Data S{sn}'); raw.freeze_panes(1,0); raw.set_column(0,len(headers)-1,15)
    shownheaders=[h.replace('waktu_utc','detik_relatif') if 'waktu_utc' in h else h for h in headers]
    raw.write_row(0,0,shownheaders,head)
    for i,row in enumerate(rows,1):
        for j,h in enumerate(headers):
            v=row.get(h,'')
            if v=='': continue
            if 'waktu_utc' in h:
                try: raw.write_number(i,j,stamp(v)-t0,numfmt)
                except (ValueError,TypeError): pass
            elif h in ('status_mq','fase','kejadian','dalam_status','luar_status','dalam_device_id','luar_device_id'):
                raw.write_string(i,j,v)
            elif v.lower() in ('true','false'): raw.write_boolean(i,j,v.lower()=='true')
            else:
                n=number(v)
                if n is not None: raw.write_number(i,j,n)
                else: raw.write_string(i,j,v)
    plot=book.add_worksheet(f'Plot S{sn}');plot.freeze_panes(1,0);plot.set_column(0,24,15)
    plot.write_row(0,0,['Menit sejak awal']+labels+[x+' MA 60s' for x in labels],head)
    queues=[deque() for _ in cols]; sums=[0.]*len(cols); stats=[[] for _ in cols]; mastats=[[] for _ in cols]
    previous=None; lastbucket=None; output=[]; gaps=[]
    for idx,row in enumerate(rows):
        t=stamp(row['waktu_utc'])-t0
        gap=previous is not None and t-previous>1.5
        if gap:
            gaps.append((idx+2,t-previous,t))
            if t-previous>5:
                output.append([previous+0.01]+[None]*24)
            for q in queues:q.clear()
            sums=[0.]*len(cols)
        values=[val(row,c) for c in cols]; avgs=[]
        for j,v in enumerate(values):
            q=queues[j]
            while q and q[0][0]<t-60: sums[j]-=q.popleft()[1]
            if v is not None: q.append((t,v)); sums[j]+=v;stats[j].append(v)
            avg=sums[j]/len(q) if q and v is not None else None
            avgs.append(avg)
            if avg is not None: mastats[j].append(avg)
        bucket=int(t//5)
        if lastbucket is not None and bucket!=lastbucket: output.append(last)
        last=[t]+values+avgs;lastbucket=bucket;previous=t
    if lastbucket is not None: output.append(last)
    # Restore chronological order when inserting a discontinuity marker.
    output.sort(key=lambda x:x[0])
    for i,values in enumerate(output,1):
        for j,v in enumerate(values):
            if v is not None: plot.write_number(i,j,v/60 if j==0 else v,numfmt)
    session_row=5+(sn-3)*85
    gs.write(session_row,1,f'Sesi {sn} — {descs[sn]}',title)
    gs.write(session_row+1,1,chronology[sn])
    gs.write(session_row+2,1,'Grafik: satu titik per 5 detik. MA: jendela 60 detik dari seluruh sampel valid.')
    # Template: MQ, suhu dan RH berdampingan, lalu tiga versi moving average.
    groups=[('Delapan sensor MQ',list(range(8)),'V'),('Suhu dalam dan luar',[8,9],'°C'),('Kelembapan dalam dan luar',[10,11],'% RH')]
    for smooth in (False,True):
        base=session_row+(5 if not smooth else 40)
        active=[]
        for group_index,(name,indexes,unit) in enumerate(groups):
            colpos=1+group_index*11
            if not any(stats[j] for j in indexes):
                gs.write(base,colpos,f'{name}: MQ mati; tidak ada data valid.',sub)
                continue
            chart=book.add_chart({'type':'scatter','subtype':'straight'})
            for k,j in enumerate(indexes):
                data_col=1+j+(12 if smooth else 0)
                color=colors[j%8] if group_index==0 else colors[k]
                chart.add_series({'name':labels[j]+(' MA 60 s' if smooth else ''),'categories':[plot.name,1,0,len(output),0], 'values':[plot.name,1,data_col,len(output),data_col], 'line':{'color':color,'width':1.2},'marker':{'type':'none'}})
            chart.set_title({'name':name+(' — moving average 60 detik' if smooth else '')})
            chart.set_x_axis({'name':'Waktu sejak awal sesi (menit)'})
            chart.set_y_axis({'name':('Tegangan sensor MQ (V)' if group_index==0 else 'Suhu (°C)' if group_index==1 else 'Kelembapan relatif (% RH)')})
            chart.set_size({'width':760,'height':325});chart.show_blanks_as('gap');chart.set_legend({'position':'bottom'})
            gs.insert_chart(base,colpos,chart)
            active.append((colpos,indexes))
        table_row=base+18
        for colpos,indexes in active:
            gs.write_row(table_row,colpos,['Analisis','Awal','Akhir','Minimum','Maksimum','Rata-rata'],head)
        for r in range(8):
            for colpos,indexes in active:
                if r>=len(indexes): continue
                j=indexes[r]; arr=mastats[j] if smooth else stats[j]
                if arr: gs.write_row(table_row+r+1,colpos,[labels[j],arr[0],arr[-1],min(arr),max(arr),statistics.fmean(arr)])
    q=book.add_worksheet(f'Mutu S{sn}');q.set_column('A:A',4);q.set_column('B:B',28);q.set_column('C:C',75)
    q.write('B2',f'Sesi {sn} — mutu dan catatan',title);q.write_row('B4',['Keterangan','Nilai'],head)
    q.write_row('B5',['Jumlah baris',len(rows)]);q.write_row('B6',['Jeda >1,5 detik',len(gaps)]);q.write_row('B7',['Sumber',f'Data mentah sesi {sn}; file asli dipertahankan terpisah'])
    q.write_row('B8',['Kondisi',descs[sn]]);q.write_row('B9',['Batasan','Snapshot USB: tidak semua scan firmware dijamin terekam; readback PCF bukan pengukuran tegangan 5V.'])
    q.write_row('B11',['Seri','Valid','Kosong/tidak valid'],head)
    for i,l in enumerate(labels): q.write_row(11+i,1,[l,len(stats[i]),len(rows)-len(stats[i])])
    q.write_row('B27',['Baris sumber','Jeda detik','Detik sejak awal'],head)
    for i,g in enumerate(gaps[:10000],27): q.write_row(i,1,list(g))
    print('session',sn,'rows',len(rows),'plot',len(output),'gaps',len(gaps),flush=True)
book.close();print('OUTPUT',out,flush=True)
