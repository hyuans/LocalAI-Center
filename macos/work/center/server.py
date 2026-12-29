from pathlib import Path
import os,subprocess as sp,re,time,threading,signal,json,collections,datetime,socket
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import HTMLResponse,StreamingResponse,PlainTextResponse
import httpx,uvicorn
here=Path(__file__).resolve().parent
root=here.parents[1]
os.chdir(root)
os.umask(0o077)
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
url='http://127.0.0.1:8765'
mlx='http://127.0.0.1:8097'
oll='http://127.0.0.1:11434'
model='Qwen4-35B-A3B-Unbound-MLX-4bit'
models={}
native={'mo':8112,'om':8113}
for key in native:models[key]=model
prefs=here/'context.json'
sizes=(8192,16384,32768,65536,131072,262144)
limits={}
limits.update(dict.fromkeys(native,262144))
def valid(k,n):
 return type(n)==int and (n in sizes or n==0 and k in ('gguf','q38'))
if prefs.exists():
 for key,n in json.loads(prefs.read_text()).items():
  if key in limits and valid(key,n):limits[key]=n
def options(n):return {'num_ctx':n} if n else {}
client=httpx.Client(trust_env=False,timeout=2)
lock=threading.Lock()
logs=collections.deque(maxlen=80)
busy=''
talk=False
last=None
def log(v):logs.appendleft(time.strftime('%H:%M:%S')+'   '+v)
def get(u):
 try:return client.get(u).raise_for_status().json()
 except Exception:return {}
def cmd(*args):return sp.run(args,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True,timeout=4).stdout
def listener(port):
 return cmd('/usr/sbin/lsof','-nP','-tiTCP:'+str(port),'-sTCP:LISTEN').strip()
def process():
 pid=listener(8097)
 if not pid.isdecimal():return None,''
 line=cmd('/bin/ps','-p',pid,'-o','command=')
 for name in native:
  if str(root/'runtime/bin/python3') in line and 'work/engines/gateway.py '+name+' ' in line:return int(pid),name
 return None,'foreign'
def state():
 global last
 pid,mode=process()
 extra=get(mlx+'/health') if mode in native else {}
 metrics=get(mlx+'/metrics') if pid and not mode in native else {}
 live=get('http://127.0.0.1:8098/live') if pid and mode in ('mo','om','fast','base') else {}
 ps={}
 loaded=[m['name'] for m in ps.get('models',[])]
 choices=([mode] if mode else [])+[next((k for k in ('gguf','q38') if models[k]==m),'foreign') for m in loaded]
 current=choices[0] if len(choices)==1 else 'foreign' if choices else ''
 ready=bool(metrics.get('server',{}).get('model_ready')) if pid else current in ('gguf','q38')
 active=metrics.get('summary',{}).get('in_flight',None if pid else 0)
 if mode in native:
  ready=bool(extra.get('model_ready'))
  active=extra.get('active',0)
 if last!=(current,ready):
  last=current,ready
  log(('就绪 ' if ready else '检测到 ')+models.get(current,'其他进程') if current else '模型未加载')
 actual=extra.get('input_limit')
 if pid:
  cap=metrics.get('server',{}).get('configured_context_limit')
  if cap:actual=cap-4096
 elif loaded:actual=ps['models'][0].get('context_length')
 return dict(limits=limits.copy(),actual=actual,current=current,ready=ready,active=active,busy=busy,chat=talk,oll='models' in ps,rows=live.get('rows',[])[:8],logs=list(logs))
def hardware():
 raw=cmd('/usr/sbin/ioreg','-r','-c','AGXAccelerator','-d','1')
 def val(k):
  m=re.search('"'+k+'"\\s*=\\s*(\\d+)',raw)
  return int(m[1]) if m else None
 v=cmd('/usr/bin/vm_stat')
 pages=dict(re.findall(r'^([^:\n]+):\s+(\d+)',v,re.M))
 used=sum(int(pages.get(k,0)) for k in ('Anonymous pages','Pages wired down','Pages occupied by compressor'))-int(pages.get('Pages purgeable',0))
 return dict(gpu=val('Device Utilization %'),allocated=val('Alloc system memory'),ram=used*os.sysconf('SC_PAGE_SIZE'),total=int(cmd('/usr/sbin/sysctl','-n','hw.memsize')))
@app.middleware('http')
async def guard(req,call):
 if req.headers.get('host')!='127.0.0.1:8765' or (req.method!='GET' and (req.headers.get('origin')!=url or req.headers.get('x-local')!='1')):return PlainTextResponse('Forbidden',403)
 res=await call(req)
 res.headers.update({'X-Frame-Options':'DENY','Cache-Control':'no-store','Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"})
 return res
@app.get('/')
def index():return HTMLResponse((here/'index.html').read_text())
@app.get('/status')
def status():return {**state(),**hardware()}
@app.get('/icon.svg')
def icon():return PlainTextResponse((here/'icon.svg').read_text(),media_type='image/svg+xml')
def waitfor(fn,seconds):
 for i in range(seconds*2):
  if fn():return
  time.sleep(.5)
 raise RuntimeError('等待超时，请查看服务状态')
def unload(k):
 if k in native:
  pid,mode=process()
  if mode!=k or get(mlx+'/health').get('active',1):raise RuntimeError('引擎忙或未就绪')
  os.kill(pid,signal.SIGTERM)
  waitfor(lambda:not listener(native[k]) and not listener(8097) and not listener(8098),60)
 elif k in ('base','fast'):
  pid,mode=process()
  if mode!=k or not pid or get(mlx+'/metrics').get('summary',{}).get('in_flight')!=0:raise RuntimeError('服务未就绪或有请求，暂不停止')
  os.kill(pid,signal.SIGTERM)
  waitfor(lambda:not listener(8097) and not listener(8098),40)
 else:
  client.post(oll+'/api/generate',json={'model':models[k],'keep_alive':0},timeout=60).raise_for_status()
  waitfor(lambda:get(oll+'/api/ps').get('models')==[],40)
 log('已释放 '+models[k])
def start(k,n):
 if k in native:
  if any(listener(port) for port in [8097,8098,*native.values()]):raise RuntimeError('推理端口被占用')
  with open(here/'engine.log','w') as f:
   p=sp.Popen([str(root/'runtime/bin/python3'),'-Es','work/engines/gateway.py',k,str(n)],stdout=f,stderr=f,start_new_session=True)
  def check_native():
   if p.poll()!=None:raise RuntimeError(k+' 加载失败，请查看引擎日志')
   return get(mlx+'/health').get('model_ready')
  try:waitfor(check_native,260)
  except Exception:
   if p.poll()==None:p.terminate()
   p.wait(timeout=45)
   raise
 elif k in ('base','fast'):
  if listener(8097) or listener(8098):raise RuntimeError('8097 或 8098 端口被占用')
  script='outputs/启动CodeBuddy模型.command' if k=='fast' else 'work/base.command'
  with open(here/'engine.log','w') as f:
   p=sp.Popen(['/bin/zsh',script],stdout=f,stderr=f,start_new_session=True,env=dict(os.environ,LOCAL_AI_KV=str(n+4096)))
  def check():
   if p.poll()!=None:raise RuntimeError('MLX 启动失败，请检查 engine.log')
   h=get(mlx+'/health')
   if h.get('preload_failures'):raise RuntimeError('模型加载失败')
   return h.get('model_ready')
  waitfor(check,150)
  if get(mlx+'/metrics').get('server',{}).get('configured_context_limit')!=n+4096:raise RuntimeError('MLX 返回的上下文与配置不一致')
 else:
  client.post(oll+'/api/generate',json={'model':models[k],'keep_alive':-1,'options':options(n)},timeout=240).raise_for_status()
  waitfor(lambda:models[k] in [m['name'] for m in get(oll+'/api/ps').get('models',[])],30)
  actual=state()['actual']
  if n and actual and actual!=n:raise RuntimeError('Ollama 实际窗口 '+str(actual)+'，未达到所选值')
 log('已加载 '+models[k]+' · '+(str(n//1024)+'K' if n else '自动'))
def change(old,k,n,prior):
 global busy
 try:
  if old:unload(old)
  if k:
   start(k,n)
   tmp=prefs.with_suffix('.tmp')
   tmp.write_text(json.dumps({**limits,k:n}))
   tmp.replace(prefs)
   limits[k]=n
 except Exception as e:
  log('切换失败 · '+str(e)[:180])
  if old and k and not state()['current']:
   try:start(old,prior)
   except Exception as e:log('恢复失败 '+str(e)[:100])
 finally:busy=''
@app.post('/change')
def control(d:dict):
 global busy
 with lock:
  k=d.get('target')
  if any(listener(port) for port in native.values()) and process()[1] not in native:raise HTTPException(409,'测试引擎正在运行，请稍后重试')
  if k not in [*models,''] or busy or talk:raise HTTPException(409,'操作无效或服务忙')
  st=state();old=st['current']
  n=d.get('context',limits.get(k))
  if k and not valid(k,n):raise HTTPException(400,'上下文长度无效')
  prior=limits.get(old)
  if old in ('fast','base') and st['actual'] in sizes:prior=st['actual']
  if old!=d.get('from') or (old==k and n==prior) or old=='foreign' or st['active']!=0:raise HTTPException(409,'状态变化或推理中，请稍后重试')
  if k in ('gguf','q38') and models[k] not in [x['name'] for x in get(oll+'/api/tags').get('models',[])]:raise HTTPException(409,'请先启动 Ollama 并确认模型已安装')
  busy='切换中' if old and k else '启动中' if k else '停止中'
  log(busy+' '+str(k or old))
  threading.Thread(target=change,args=(old,k,n,prior),daemon=True).start()
  return {'ok':True}
@app.post('/chat')
def chat(d:dict):
 global talk
 with lock:
  st=state();k=st['current']
  if talk or busy or not st['ready'] or k!=d.get('mode') or k not in models:raise HTTPException(409,'模型未就绪或已切换')
  msgs=d.get('messages',[])
  if not msgs or any(m.get('role') not in ('user','assistant') or not isinstance(m.get('content'),str) for m in msgs):raise HTTPException(400,'消息格式错误')
  talk=True
 async def stream():
  global talk
  try:
   async with httpx.AsyncClient(trust_env=False,timeout=1800) as c:
    if k in ('gguf','q38'):
     async with c.stream('POST',oll+'/api/chat',json=dict(model=models[k],messages=msgs,stream=True,keep_alive=-1,options={**options(limits[k]),'num_predict':4096})) as r:
      r.raise_for_status()
      async for line in r.aiter_lines():
       if line:
        part=json.loads(line)
        yield part.get('error') or part.get('message',{}).get('content','')
     return
    async with c.stream('POST',mlx+'/v1/chat/completions',json=dict(model=models[k],messages=msgs,stream=True,max_tokens=4096)) as r:
     r.raise_for_status()
     async for line in r.aiter_lines():
      if line.startswith('data: ') and line!='data: [DONE]':
       for x in json.loads(line[6:]).get('choices',[]):
        yield x.get('delta',{}).get('content') or ''
  except Exception as e:yield '请求失败 · '+str(e)[:150]
  finally:talk=False
 return StreamingResponse(stream(),media_type='text/plain',headers={'X-Content-Type-Options':'nosniff'})
if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=8765,access_log=False)
