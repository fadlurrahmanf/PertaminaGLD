import json,pathlib,zipfile,xml.etree.ElementTree as E,sys,re
p=pathlib.Path(__file__).parent
name=sys.argv[1]
book=p/name
if 'Gabungan' in name:
    d=json.loads((p/'data_gabungan_ma.json').read_text(encoding='utf-8')); sources={'Data Grafik Sesi 1':d['ha'],'Data Grafik Sesi 2':d['hb']}
else:
    d=json.loads((p/'data_excel.json').read_text(encoding='utf-8'));sources={'Data Grafik':d['chart']}
ns='http://schemas.openxmlformats.org/drawingml/2006/chart'
tag=lambda x:'{'+ns+'}'+x
E.register_namespace('c',ns)
tmp=book.with_suffix('.tmp.xlsx'); charts=0
with zipfile.ZipFile(book) as src, zipfile.ZipFile(tmp,'w') as dst:
    for item in src.infolist():
        content=src.read(item.filename)
        if item.filename.startswith('xl/drawings/charts/chart') and item.filename.endswith('.xml'):
            tree=E.fromstring(content);charts+=1
            style=tree.find('.//'+tag('scatterStyle'))
            if style is not None: style.set('val','line')
            chart=tree.find(tag('chart'))
            if chart is not None:
                blank=chart.find(tag('dispBlanksAs'))
                if blank is None: blank=E.SubElement(chart,tag('dispBlanksAs'))
                blank.set('val','gap')
            for ref in tree.findall('.//'+tag('numRef')):
                f=ref.find(tag('f'))
                if f is None or not f.text: continue
                m=re.match(r"'([^']+)'!\$([A-Z]+)\$2:\$[A-Z]+\$\d+",f.text)
                if not m or m[1] not in sources: raise ValueError(f.text)
                rows=sources[m[1]];idx=0
                for c in m[2]:idx=idx*26+ord(c)-64
                idx-=1
                cache=ref.find(tag('numCache'))
                if cache is None:cache=E.SubElement(ref,tag('numCache'))
                cache.clear();E.SubElement(cache,tag('formatCode')).text='General';E.SubElement(cache,tag('ptCount'),{'val':str(len(rows))})
                for i,row in enumerate(rows):
                    value=row[idx]
                    if isinstance(value,(float,int)) and not isinstance(value,bool):
                        pt=E.SubElement(cache,tag('pt'),{'idx':str(i)});E.SubElement(pt,tag('v')).text=str(value)
            content=E.tostring(tree,encoding='utf-8',xml_declaration=True)
        dst.writestr(item,content)
tmp.replace(book)
print(name,'grafik',charts,'cache terisi')
