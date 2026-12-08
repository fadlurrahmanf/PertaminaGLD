import json, pathlib, zipfile, xml.etree.ElementTree as E

folder=pathlib.Path(r'D:\Github\PertaminaGLD\outputs\gld4-sesi1-report')
p=folder/'GLD4_Sesi1_Pendinginan_Pemanasan_v2.xlsx'
tmp=folder/'GLD4_Sesi1_Pendinginan_Pemanasan.tmp.xlsx'
data=json.loads((folder/'data.json').read_text(encoding='utf-8'))['rows']
ns='http://schemas.openxmlformats.org/drawingml/2006/chart'
def tag(name): return '{'+ns+'}'+name
E.register_namespace('c',ns)
with zipfile.ZipFile(p) as src, zipfile.ZipFile(tmp,'w') as dst:
    for item in src.infolist():
        content=src.read(item.filename)
        if item.filename.startswith('xl/drawings/charts/chart') and item.filename.endswith('.xml'):
            tree=E.fromstring(content)
            style=tree.find('.//'+tag('scatterStyle'))
            if style is not None: style.set('val','line')
            for numref in tree.findall('.//'+tag('numRef')):
                f=numref.find(tag('f'))
                if f is None or not f.text or 'Raw Sesi 1' not in f.text: continue
                col=f.text.split('$')[1]
                idx=0
                for char in col: idx=idx*26+ord(char)-ord('A')+1
                idx-=1
                cache=numref.find(tag('numCache'))
                if cache is None: cache=E.SubElement(numref,tag('numCache'))
                cache.clear()
                E.SubElement(cache,tag('formatCode')).text='General'
                E.SubElement(cache,tag('ptCount'),{'val':str(len(data))})
                for n,row in enumerate(data):
                    v=row[idx]
                    if isinstance(v,(int,float)) and not isinstance(v,bool):
                        pt=E.SubElement(cache,tag('pt'),{'idx':str(n)})
                        E.SubElement(pt,tag('v')).text=str(v)
            content=E.tostring(tree,encoding='utf-8',xml_declaration=True)
        dst.writestr(item,content)
tmp.replace(p)
print('Dibuat cache grafik berdasarkan data asli:',len(data),'baris')
