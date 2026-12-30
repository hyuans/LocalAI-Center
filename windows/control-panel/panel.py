from __future__ import annotations
import csv
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen
import psutil
import engines
import monitor
SHARED=Path(__file__).resolve().parent/'shared'
if not (SHARED/'benchmark.py').is_file():SHARED=Path(__file__).resolve().parents[2]/'shared'
sys.path.insert(0,str(SHARED))
import benchhub
import lab

HOME = Path(__file__).resolve().parent
ROOT = HOME.parent / 'Strata'
PYTHON = ROOT / '.venv/Scripts/python.exe'
RELEASE = HOME.parent / 'Runtime/terminal/current'
RELEASE_FILE = HOME / 'release-runtime.json'
def release_runtime():
    if RELEASE_FILE.exists():
        return json.loads(RELEASE_FILE.read_text(encoding='utf-8'))
    return None

def allowed_engine(path):
    p = Path(path).resolve()
    if p == (ROOT / 'engine/strata.exe').resolve():
        return True
    runtime = release_runtime()
    if not runtime:
        return False
    engines = [runtime['engine']] + [item['engine'] for item in runtime.get('family_engines', {}).values()]
    return any(p == Path(engine).resolve() for engine in engines)

def server_paths():
    return {str(ROOT / 'serve/server.py').lower(), str(RELEASE / 'serve/server.py').lower()}
PORT = 8765
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
CANCEL=threading.Event()
GATE=threading.Lock()
STATE = {'busy': False, 'operation': '', 'error': '', 'notice': '', 'selected': ''}
GPU_CACHE = {'at': 0, 'value': []}

def models():
    result = []
    for file in sorted(ROOT.glob('strata-*.json')):
        try:
            cfg = json.loads(file.read_text(encoding='utf-8'))
            args = cfg['args']
            if not allowed_engine(cfg['exe']):
                continue
            paths = [cfg.get('tokenizer', '')]
            for flag in ('--pack', '--native', '--ple-gguf', '--mtp'):
                if flag in args:
                    paths.append(args[args.index(flag) + 1])
            ready = all(p and Path(p).exists() for p in paths)
            sc = 'sc117' in file.stem.lower()
            info = cfg.get('panel', {})
            result.append({'id': file.stem, 'name': info.get('name', 'SC117 · Uncensored' if sc else 'Qwen · 原版'),
                           'subtitle': info.get('subtitle', 'Qwen3.8-Flash-Next'), 'variant': info.get('variant', 'Abliterated' if sc else 'Original'),
                           'quant': info.get('quant', 'IQ3_S'), 'context': int(args[args.index('--max-context') + 1]) if '--max-context' in args else 0,
                           'model_name': cfg.get('model_name', file.stem), 'ready': ready, 'config': file.name})
        except (KeyError, ValueError, OSError, TypeError):
            continue
    for m in result:m.update(engine="Strata",port=8080)
    for m in engines.entries():
        if m['ready']:m['context']=monitor.context(m)
        result.append(m)
    return result

def save_selection(model_id):
    STATE['selected'] = model_id
    tmp = HOME / 'settings.tmp'
    tmp.write_text(json.dumps({'selected': model_id}), encoding='utf-8')
    tmp.replace(HOME / 'settings.json')

def servers():
    found = []
    for p in psutil.process_iter(['name', 'cmdline']):
        try:
            if (p.info['name'] or '').lower() in ('python.exe', 'pythonw.exe') and any(
                item.lower() in server_paths() for item in (p.info['cmdline'] or [])):
                found.append(p)
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
    return found

def health():
    try:
        with engines.local.open('http://127.0.0.1:8080/health', timeout=1) as r:
            value = json.load(r)
            return value if value.get('service') == 'strata' else None
    except Exception:
        return None

def gpu_metrics():
    if time.monotonic() - GPU_CACHE['at'] < 5:
        return GPU_CACHE['value']
    GPU_CACHE['at'] = time.monotonic()
    try:
        output = subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.used,memory.total,utilization.gpu', '--format=csv,noheader,nounits'], creationflags=subprocess.CREATE_NO_WINDOW, timeout=3, text=True)
        GPU_CACHE['value'] = [dict(name=r[0].strip(), used=float(r[1]), total=float(r[2]), utilization=float(r[3])) for r in csv.reader(io.StringIO(output))]
    except Exception:
        GPU_CACHE['value'] = []
    return GPU_CACHE['value']

def snapshot():
    available = models()
    h = health()
    active = next((m['id'] for m in available if h and m['model_name'] == h.get('model')), None)
    running = servers()
    phase = 'running' if h and h.get('loaded') else 'loading' if running else 'stopped'
    extra=engines.processes()
    if extra:
        key=next(iter(extra))
        h=engines.probe(key)
        active=key if h and h.get('loaded') else None
        phase='running' if active else 'loading'
        running.extend(p for group in extra.values() for p in group)
    current=active or (next(iter(extra)) if extra else STATE['selected'])
    port=next((m['port'] for m in available if m['id']==current),8080)
    url=f'http://127.0.0.1:{port}'
    memory = psutil.virtual_memory()
    return {**STATE, **monitor.metrics(available,active), 'token': TOKEN, 'models': available, 'active': active, 'health': h,
            'phase': phase, 'pids': [p.pid for p in running], 'gpu': gpu_metrics(),
            'memory': {'used': memory.used, 'total': memory.total}, 'chat_url': url,
            'root': str(ROOT), 'runtime': release_runtime(), 'api_url': url+'/v1'}

def stop_service():
    victims = {}
    extra=engines.processes()
    for p in servers()+[p for group in extra.values() for p in group]:
        try:
            for child in p.children(recursive=True):
                victims[child.pid] = child
            victims[p.pid] = p
        except psutil.NoSuchProcess:
            pass
    # Include only a remaining engine belonging to this exact installation.
    for p in psutil.process_iter(['exe']):
        try:
            if p.info['exe'] and Path(p.info['exe']).name.lower()=='strata.exe' and allowed_engine(p.info['exe']):
                victims[p.pid] = p
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            pass
    for p in reversed(list(victims.values())):
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(list(victims.values()), timeout=15)
    if alive:
        raise RuntimeError('服务未能停止，请查看运行日志。')
    for _ in range(20):
        if not health() and not engines.processes() and not any(engines.occupied(engines.EXTRA[k]['port']) for k in extra):
            return
        time.sleep(.25)
    raise RuntimeError('仍有推理服务响应，已停止切换。')

def start_service(model_id):
    match = next((m for m in models() if m['id'] == model_id), None)
    if not match or not match['ready']:
        raise ValueError('模型文件不完整，无法启动。')
    if model_id in engines.EXTRA:
        return engines.launch(model_id,CANCEL)
    cfg = json.loads((ROOT / match['config']).read_text(encoding='utf-8'))
    # Adapt both models to the current single GPU without changing source configs.
    cfg['gpu'] = 0
    cfg['gpus_asked'] = True
    cfg.pop('layer_split', None)
    cfg['host'] = '127.0.0.1'
    cfg['port'] = 8080
    cfg['fit_max_tokens'] = True
    runtime_release = release_runtime()
    if runtime_release and match['subtitle'] == 'Qwen4-35B-A3B':
        family_runtime = runtime_release.get('family_engines', {}).get('qwen4-35b-a3b')
        if not family_runtime:
            raise RuntimeError('Qwen4 专用引擎尚未安装完成。')
        runtime_release = {**runtime_release, **family_runtime}
    if runtime_release:
        cfg['exe'] = runtime_release['engine']
        cfg['cwd'] = str(RELEASE)
        cfg['lib_dirs'] = runtime_release.get('lib_dirs', [])
        if cfg.get('vision'):
            cfg['vision']['exe'] = runtime_release['vision']
    service_python = Path(runtime_release['python']) if runtime_release else PYTHON
    service_script = RELEASE / 'serve/server.py' if runtime_release else ROOT / 'serve/server.py'
    if '--vram-reserve-mib' not in cfg['args']:
        cfg['args'] += ['--vram-reserve-mib', '2048']
    runtime = HOME / (model_id + '.runtime.json')
    runtime.write_text(json.dumps(cfg, indent=1), encoding='utf-8')
    with (HOME / 'service-console.log').open('ab', buffering=0) as log:
        process = subprocess.Popen([str(service_python), '-u', str(service_script), '--engine', 'strata', '--config', str(runtime), '--port', '8080'], cwd=cfg.get('cwd', str(ROOT)), stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError('启动失败，请查看控制面板日志。')
        h = health()
        if h and h.get('loaded') and h.get('model') == match['model_name']:
            return
        if CANCEL.wait(1):return
    raise RuntimeError('加载超过 6 分钟，服务可能仍在加载，请查看日志。')

def switch_model(model_id,context=None):
    rollback=None
    try:
            ext=engines.processes()
            h=engines.probe(model_id) if model_id in ext else health()
            target = next(m for m in models() if m['id'] == model_id)
            if context in (None,target["context"]) and len(ext)+bool(servers())<=1 and h and h.get('loaded') and h.get('model') == target['model_name']:
                STATE['notice'] = '该模型已在运行。'
            else:
                STATE['operation'] = '停止当前服务' if servers() or ext else '加载模型'
                if engines.occupied(target['port']) and not (model_id in ext or (target['port']==8080 and health() and servers())):
                    raise RuntimeError('目标端口已被占用，请先检查该端口。')
                stop_service()
                STATE['operation']='等待显存释放'
                for _ in range(30):
                    GPU_CACHE['at']=0
                    cards=gpu_metrics()
                    if not cards or cards[0]['total']-cards[0]['used']>= (21000 if target['engine']=='Seppia' else 8192):break
                    if CANCEL.wait(1):return
                else:raise RuntimeError('可用显存不足，请检查其他 GPU 程序。')
                STATE['operation'] = '加载模型'
                if CANCEL.is_set():return
                if context and target['context']!=context:
                    rollback=monitor.apply(target,context)
                start_service(model_id)
                STATE['notice'] = '模型已就绪，可以开始聊天。'
    except Exception:
        if rollback:rollback[0].write_bytes(rollback[1])
        raise

def action_worker(action, model_id, context=None):
    try:
        if action == 'lab':
            lab.run(model_id,snapshot,STATE,CANCEL)
        elif action == 'compare':
            benchhub.run(model_id,snapshot,switch_model,stop_service,STATE,CANCEL)
        elif action == 'stop':
            stop_service()
            STATE['notice'] = '服务已停止，显存正在释放。'
        else:
            switch_model(model_id,context)
            if not CANCEL.is_set():save_selection(model_id)
    except Exception as error:
        STATE['error'] = str(error)
    finally:
        with GATE:
            if CANCEL.is_set():
                try:
                    stop_service()
                    STATE.update(error='',notice='已取消加载，服务已停止。')
                except Exception as err:
                    STATE.update(error=str(err),notice='')
            STATE.update(busy=False,operation='')
            LOCK.release()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def host_valid(self):
        return self.headers.get('Host') in (f'127.0.0.1:{PORT}', f'localhost:{PORT}')

    def send(self, code, data, content_type='application/json; charset=utf-8'):
        raw = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, (dict, list)) else data
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.host_valid():
            return self.send(403, {'error': '仅允许本机访问'})
        path = self.path.split('?')[0]
        if path=='/hub.ico':
            icon=HOME/'hub.ico'
            if icon.exists():return self.send(200,icon.read_bytes(),'image/x-icon')
            return self.send(200,(SHARED/'icon.svg').read_bytes(),'image/svg+xml')
        if path == '/':
            return self.send(200, (HOME / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if path=='/lab':
            return self.send(200,(SHARED/'lab.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/lab':
            return self.send(200,lab.status())
        if path=='/buddy':
            return self.send(200,(SHARED/'buddy.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/buddy':
            return self.send(200,benchhub.status('buddy'))
        if path=='/compare':
            return self.send(200,(SHARED/'compare.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/compare':
            return self.send(200,benchhub.status())
        if path=='/monitor':
            return self.send(200,(HOME/'monitor.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/api/monitor':
            key=self.path.partition('?')[2]
            m=next((m for m in models() if m['id']==key),None)
            if not m:return self.send(404,{'error':'未知配置'})
            return self.send(200,monitor.detail(m,key in engines.processes()))
        if path == '/api/status':
            return self.send(200, snapshot())
        if path == '/api/logs':
            entries = models()
            h = health()
            selected = next((m for m in entries if h and m['model_name'] == h.get('model')), None)
            if not selected:
                selected = next((m for m in entries if m['id'] == STATE['selected']), None)
            paths = [HOME / 'service-console.log']
            key=STATE['selected'] if STATE['busy'] or STATE['error'] else next(iter(engines.processes()),None)
            if key in engines.EXTRA:paths=engines.EXTRA[key]['logs']
            elif selected and 'config' in selected:
                cfg = json.loads((ROOT / selected['config']).read_text(encoding='utf-8'))
                if cfg.get('log'):
                    paths.append(Path(cfg['log']))
            text = []
            for file in paths:
                if file.exists():
                    with file.open('rb') as stream:
                        stream.seek(max(0, file.stat().st_size - 18000))
                        text.append(file.name + '\n' + stream.read().decode('utf-8', errors='replace'))
            return self.send(200, {'text': '\n\n'.join(text) or '暂无运行日志。'})
        self.send(404, {'error': '未找到页面'})

    def do_POST(self):
        if not self.host_valid() or not secrets.compare_digest(self.headers.get('X-Strata-Token', ''), TOKEN):
            return self.send(403, {'error': '请求验证失败，请刷新页面。'})
        if self.headers.get('Origin') not in (None, f'http://127.0.0.1:{PORT}', f'http://localhost:{PORT}'):
            return self.send(403, {'error': '来源不允许'})
        if self.path != '/api/action':
            return self.send(404, {'error': '未知操作'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384:
                raise ValueError('无效请求大小')
            body = json.loads(self.rfile.read(length))
            action = body.get('action')
            model_id = body.get('model')
            context=body.get('context')
            if context is not None and (type(context)!=int or context not in (8192,16384,32768,65536,131072,262144)):
                raise ValueError('上下文长度无效')
            if action=='cancel_lab':
                lab.STOP.set()
                return self.send(200,{'ok':True})
            if action=='lab':
                model_id=lab.validate(body)
                if snapshot()['active']!='seppia-heretic':raise ValueError('请先启动 Seppia Qwen4 Heretic v3')
            if action=='cancel_compare':
                benchhub.cancel.set()
                return self.send(200,{'ok':True})
            if action=='compare':
                model_id=body.get('ids')
                valid=[m['id'] for m in models() if m['ready']]
                if not isinstance(model_id,list) or not model_id or len(model_id)>len(valid) or any(k not in valid for k in model_id) or len(set(model_id))!=len(model_id):
                    raise ValueError('请勾选可用模型')
            if action not in ('start','stop','switch','compare','lab'):
                raise ValueError('未知操作')
            if action not in ('compare','stop','lab') and not any(m['id'] == model_id and m['ready'] for m in models()):
                raise ValueError('请选择已安装的模型')
            with GATE:
                if not LOCK.acquire(blocking=False):
                    if action=='stop':
                        CANCEL.set()
                        STATE['operation']='停止服务'
                        return self.send(202,{'ok':True})
                    return self.send(409,{'error':'正在处理上一项操作。'})
                CANCEL.clear()
                STATE.update(busy=True,error='',notice='',operation='停止服务' if action=='stop' else '准备启动')
                if action=='lab':lab.prepare()
                elif action=='compare':benchhub.prepare('buddy' if body.get('suite')=='buddy' else 'general')
                elif action!='stop':STATE['selected']=model_id
            threading.Thread(target=action_worker, args=(action, model_id, context), daemon=True).start()
            return self.send(202, {'ok': True})
        except (ValueError, TypeError) as error:
            return self.send(400, {'error': str(error)})

if __name__ == '__main__':
    try:
        STATE['selected'] = json.loads((HOME / 'settings.json').read_text())['selected']
    except Exception:
        STATE['selected'] = 'strata-sc117-iq3_s'
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
