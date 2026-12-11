import re,html,subprocess,sys,os
src=open('LAPORAN-NULLING-GLD4.md',encoding='utf8').read().splitlines()
def inl(t):
    t=html.escape(t,quote=False)
    t=re.sub(r'`([^`]+)`',r'<code>\1</code>',t)
    t=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',t)
    t=re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])',r'<i>\1</i>',t)
    return t
o=[];i=0;lst=None
def close():
    global lst
    if lst: o.append('</%s>'%lst); lst=None
while i<len(src):
    l=src[i]
    if l.startswith('|'):
        close(); rows=[]
        while i<len(src) and src[i].startswith('|'):
            rows.append([c.strip() for c in src[i].strip().strip('|').split('|')]); i+=1
        o.append('<table>')
        for k,r in enumerate(rows):
            if k==1: continue
            tag='th' if k==0 else 'td'
            o.append('<tr>'+''.join(f'<{tag}>{inl(c)}</{tag}>' for c in r)+'</tr>')
        o.append('</table>'); continue
    m=re.match(r'(#+) (.*)',l)
    if m: close(); n=len(m.group(1)); o.append(f'<h{n}>{inl(m.group(2))}</h{n}>')
    elif re.match(r'\s*- ',l):
        if lst!='ul': close(); o.append('<ul>'); lst='ul'
        o.append('<li>'+inl(re.sub(r'^\s*- ','',l))+'</li>')
    elif re.match(r'\d+\. ',l):
        if lst!='ol': close(); o.append('<ol>'); lst='ol'
        o.append('<li>'+inl(re.sub(r'^\d+\. ','',l))+'</li>')
    elif l.strip()=='': close()
    else: close(); o.append('<p>'+inl(l)+'</p>')
    i+=1
close()
css='body{font-family:Segoe UI,Arial;font-size:11pt;line-height:1.4;margin:0}h1{font-size:20pt}h2{font-size:15pt;border-bottom:1px solid #999;margin-top:18px}h3{font-size:12pt}table{border-collapse:collapse;margin:6px 0;width:100%}th,td{border:1px solid #888;padding:3px 6px;font-size:10pt;text-align:left}th{background:#e8eef4}code{background:#f0f0f0;font-size:9.5pt}tr{page-break-inside:avoid}'
open('laporan.html','w',encoding='utf8').write(f'<!doctype html><meta charset="utf-8"><style>{css}</style>'+'\n'.join(o))
