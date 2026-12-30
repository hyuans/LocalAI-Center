import json,re,time,statistics
from pathlib import Path
import engines
H=Path(__file__).parent
def tail(p):
    try:
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-512000))
            return f.read().decode('utf8','replace')
    except OSError:return ''
def samples(m):
    k=m['id']
    if k=='seppia-heretic':
        data=tail(engines.EXTRA[k]['logs'][-1])
        for a,b,c,d,t in re.findall(r'^request id=.*?reused=(\d+) prefilled=(\d+) generated=(\d+) prefill_s=([\d.]+) decode_s=([\d.]+)',data,re.M):
            yield int(a)+int(b),int(b),int(c),int(b)/max(.001,float(d)),int(c)/max(.001,float(t))
    elif k.startswith('basalt-'):
        data=tail(engines.EXTRA[k]['logs'][-1])
        for a,b,t,c,v in re.findall(r'done +pp=(\d+)/(\d+)c +([\d.]+)s(?: +[\d.]+t/s)? +tg=(\d+) +([\d.]+)t/s',data):
            n=max(0,int(a)-int(b))
            yield int(a),n,int(c),n/float(t) if float(t) else None,float(v)
    else:
        data=tail(H.parent/'Strata'/(k+'.log'))
        for a,b,v,c,w in re.findall(r'prompt (\d+) tokens = \d+ reused \+ (\d+) read in .*?\(([\d.]+) tok/s\), (\d+) generated in .*?\(([\d.]+) tok/s\)',data):
            yield int(a),int(b),int(c),float(v),float(w)
def metrics(items,active):
    table={}
    recent=None
    for m in items:
        rows=list(samples(m))
        if rows and m['id']==active:recent=rows[-1]
        cells=[]
        for lo,hi in [(0,1024),(1024,4096),(4096,16384),(16384,32768),(32768,65536),(65536,131072),(131072,262145)]:
            group=[r for r in rows if lo<=r[0]<hi and r[2]>=16 and r[4]>0]
            def med(i):
                vals=[r[i] for r in group if r[i] and (i==4 or r[1]>=128)]
                return round(statistics.median(vals),1) if vals else None
            cells.append([med(3),med(4),len(group)])
        table[m['id']]=cells
    return dict(recent=recent,table=table)
def context(m):
    if m['id'].startswith('basalt-'):
        return json.loads(engines.EXTRA[m['id']]['files'][0].read_text(encoding='utf-8-sig'))['models'][0]['max-context']
    return int(re.search(r"'--ctx','(\d+)'",engines.EXTRA[m['id']]['script'].read_text(encoding='utf-8-sig'))[1])
def apply(m,n):
    key=m['id']
    if key.startswith('basalt-'):
        path=engines.EXTRA[key]['files'][0]
        cfg=json.loads(path.read_text(encoding='utf-8-sig'))
        cfg['models'][0]['max-context']=n
        data=json.dumps(cfg,indent=2)
    elif key=='seppia-heretic':
        path=engines.EXTRA[key]['script']
        data=re.sub(r"'--ctx','\d+'",f"'--ctx','{n}'",path.read_text(encoding='utf-8-sig'))
    else:
        path=H.parent/'Strata'/m['config']
        cfg=json.loads(path.read_text(encoding='utf8'))
        a=cfg['args']
        a[a.index('--max-context')+1]=str(n)
        data=json.dumps(cfg,ensure_ascii=False,indent=2)
    old=path.read_bytes()
    backup=path.with_name(path.name+'.before-hub-context')
    if not backup.exists():backup.write_bytes(old)
    tmp=path.with_suffix('.hubtmp')
    tmp.write_text(data,encoding='utf-8-sig' if old.startswith(b'\xef\xbb\xbf') else 'utf8')
    tmp.replace(path)
    return path,old

def detail(m,active):
    k=m['id']
    rows=list(samples(m))[-64:]
    live={}
    timings=[]
    if k=='seppia-heretic':
        data=tail(engines.EXTRA[k]['logs'][-1])
        tt=dict(re.findall(r'^chat id=(\S+) .*?ttft_s=([\d.]+)',data,re.M))
        timings=[(float(tt[i]) if i in tt else None,float(a)+float(b)) for i,a,b in re.findall(r'^request id=(\S+) .*?prefill_s=([\d.]+) decode_s=([\d.]+)',data,re.M)]
        if active:
            try:
                with engines.local.open('http://127.0.0.1:8003/metrics',timeout=.35) as f:
                    text=f.read().decode()
                def val(name):
                    return sum(float(x) for x in re.findall('^seppia_'+name+r'\{.*?\} ([\d.]+)',text,re.M))
                live=dict(busy=val('requests_running'),p=val('live_prefill_tok_s'),d=val('live_decode_tok_s'),cancel=val('requests_cancelled_total'),reject=val('requests_rejected_total'))
            except OSError:pass
    elif k.startswith('basalt-'):
        path=engines.EXTRA[k]['logs'][-1]
        data=tail(path)
        for line in data.splitlines():
            if ' done ' in line and 'pp=' in line:
                t=re.search(r'ttft=([\d.]+)s',line)
                timings.append((float(t[1]) if t else None,None))
        if active and path.exists() and time.time()-path.stat().st_mtime<6:
            hit=re.search(r'live .*?tg=(\d+)/\d+ +([\d.]+)t/s',data.strip().split('\n')[-1])
            if hit:live=dict(busy=1,d=float(hit[2]),generated=int(hit[1]))
    out=[]
    for j,r in enumerate(reversed(rows),1):
        first,total=timings[-j] if j<=len(timings) else (None,None)
        a,b,c,p,d=r
        if total is None and p and d:total=b/p+c/d
        out.append([*r,first,total])
    return dict(rows=out,live=live)
