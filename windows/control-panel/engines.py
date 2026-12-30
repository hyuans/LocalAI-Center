import json, subprocess, time, socket
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
import psutil

BASE=Path(__file__).resolve().parents[2]
B=BASE/'basalt'
S=BASE/'seppia'
# Optional local engine definitions stay outside version control.
EXTRA={}
profiles=Path(__file__).with_name('profiles.json')
if profiles.exists():
    for key,x in json.loads(profiles.read_text(encoding='utf-8-sig')).items():
        if key not in ('seppia-heretic','basalt-sc117'):raise ValueError('未知引擎')
        for field in ('exe','script'):x[field]=BASE/x[field]
        for field in ('files','logs'):x[field]=[BASE/p for p in x[field]]
        EXTRA[key]=x
local=build_opener(ProxyHandler({}))
def entries():
    for key,x in EXTRA.items():
        yield dict(id=key,context=262144,ready=all(p.is_file() for p in [x['exe'],x['script'],*x['files']]),**{k:v for k,v in x.items() if k not in ('exe','script','files','logs')})

def processes():
    found={}
    for p in psutil.process_iter(['name']):
        if (p.info['name'] or '').lower() not in ('seppia.exe','basalt.exe'):continue
        try:
            for key,x in EXTRA.items():
                if Path(p.exe())!=x['exe']:continue
                args=[a.lower() for a in p.cmdline()]
                if 'serve' in args and str(x['files'][0]).lower() in args:
                    found.setdefault(key,[]).append(p)
        except (psutil.Error,OSError):pass
    return found

def probe(key):
    x=EXTRA[key]
    try:
        url='http://127.0.0.1:'+str(x['port'])+('/health' if key=='basalt-sc117' else '/v1/models')
        with local.open(url,timeout=1) as r:data=json.load(r)
        if key=='basalt-sc117':
            if data.get('service')=='basalt' and data.get('model')==x['model_name']:return data
        elif any(m.get('id')==x['model_name'] for m in data['data']):
            return dict(service='seppia',loaded=True,model=x['model_name'])
    except (OSError,ValueError,KeyError,TypeError):pass
    return None

def occupied(port):
    with socket.socket() as sock:
        sock.settimeout(.2)
        return sock.connect_ex(('127.0.0.1',port))==0

def launch(key,cancel):
    x=EXTRA[key]
    if occupied(x['port']):raise RuntimeError(f"端口 {x['port']} 已占用，请检查其他程序。")
    with (x['script'].parent/'launcher.log').open('ab') as log:
        launcher=subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(x['script']),'-NoBrowser'],stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(360):
        if cancel.is_set():
            if launcher.poll() is None:
                launcher.kill()
                launcher.wait(timeout=5)
            return
        if key in processes() and (probe(key) or {}).get('loaded'):return
        if launcher.poll() is not None and key not in processes():
            raise RuntimeError(x['engine']+' 已退出，请查看运行日志。')
        cancel.wait(1)
    raise RuntimeError('模型加载超时，请查看运行日志。')
