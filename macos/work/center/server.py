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
import sys,copy,importlib.util
sys.path.insert(0,str(root/'work/engines'))
import engine
native=engine.ports
prefs=here/'context.json'
settings=json.loads(prefs.read_text()) if prefs.exists() else {}
library=engine.catalog()
om_installed=importlib.util.find_spec('omlx') is not None

def profiles(k):
 # 旧配置只迁移到原先使用的模型；不将 Qwen4 的开关传播给其他模型。
 available=library[k]
 legacy=engine.alternate if 'dflash' in settings and k=='mo' else engine.standard
 saved=settings.get('profiles',{}).get(k,{})
 rows=[]
 for name,item in available.items():
  pref=saved.get(name,{})
  default=settings.get(k) if name==legacy else None
  n=pref.get('context',default)
  enabled=pref.get('dflash',settings.get('dflash',False) if name==legacy else False)
  rows.append(dict(item,id=name,context=n if n in engine.sizes else item['default'],
                   dflash=item['compatible'] and enabled is True))
 return rows

def selected(k):
 for name in (settings.get('selected',{}).get(k),engine.standard,engine.alternate):
  if name in library[k]:return name
 return next(iter(library[k]),'')

def save(k,name,n,enable):
 global settings
 # 复制后原子替换，保留未知字段及暂时离线的模型。
 new=copy.deepcopy(settings)
 new.setdefault('selected',{})[k]=name
 new.setdefault('profiles',{}).setdefault(k,{}).setdefault(name,{}).update(context=n,dflash=enable)
 tmp=prefs.with_suffix('.tmp')
 tmp.write_text(json.dumps(new,ensure_ascii=False,indent=2))
 tmp.replace(prefs)
 settings=new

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
 if not pid.isdecimal():return None,'foreign' if pid else ''
 line=cmd('/bin/ps','-p',pid,'-o','command=')
 for name in native:
  if ' -Es '+str(root/'work/engines/gateway.py')+' '+name+' ' in line:return int(pid),name
 return None,'foreign'
def state():
 global last
 pid,mode=process()
 extra=get(mlx+'/health') if mode in native else {}
 live=get('http://127.0.0.1:8098/live') if mode in native else {}
 ready=bool(extra.get('model_ready'))
 model=extra.get('model','')
 if last!=(mode,model,ready):
  last=mode,model,ready
  log(('就绪 ' if ready else '检测到 ')+(model or mode) if mode else '模型未加载')
 return dict(om_installed=om_installed,profiles={k:profiles(k) for k in native},selected={k:selected(k) for k in native},
             draft_ready=engine.draft_ready(),dflash=extra.get('dflash',False),model=model,
             actual=extra.get('input_limit'),current=mode,ready=ready,active=extra.get('active',0),
             busy=busy,chat=talk,rows=live.get('rows',[])[:8],logs=list(logs))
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
 pid,mode=process()
 if mode!=k or get(mlx+'/health').get('active',1):raise RuntimeError('引擎忙或未就绪')
 os.kill(pid,signal.SIGTERM)
 waitfor(lambda:not listener(native[k]) and not listener(8097) and not listener(8098),60)
 log('已释放 '+k)

def start(k,name,n,enable):
 ports=[8097,8098,*native.values()]+([18089] if engine.alias(k,name) else [])
 if any(listener(port) for port in ports):raise RuntimeError('推理端口被占用')
 with open(here/'engine.log','w') as f:
  p=sp.Popen([str(root/'runtime/bin/python3'),'-Es',str(root/'work/engines/gateway.py'),
              k,str(n),'on' if enable else 'off',name],stdout=f,stderr=f,start_new_session=True)
 def check_native():
  if p.poll()!=None:raise RuntimeError(k+' 加载失败，请查看引擎日志')
  h=get(mlx+'/health')
  return h.get('model_ready') and h.get('model')==name and h.get('dflash')==enable
 try:waitfor(check_native,260)
 except Exception:
  if p.poll()==None:p.terminate()
  p.wait(timeout=45)
  raise
 log('已加载 '+name+' · '+str(n//1024)+'K'+(' · DFlash 2' if enable else ''))

def change(prior,target):
 global busy
 try:
  if prior:unload(prior[0])
  if target:
   start(*target)
   save(*target)
 except Exception as e:
  log('切换失败 · '+str(e)[:180])
  if prior and target and not process()[1]:
   try:start(*prior)
   except Exception as e:log('恢复失败 '+str(e)[:100])
 finally:busy=''

@app.post('/change')
def control(d:dict):
 global busy
 with lock:
  k=d.get('target')
  if not isinstance(k,str) or k not in [*native,''] or busy or talk:
   raise HTTPException(409,'操作无效或服务忙')
  st=state()
  old=st['current']
  if old and (old not in native or not st['ready'] or st['active']):
   raise HTTPException(409,'服务未就绪或推理中')
  if not old and any(listener(port) for port in native.values()):
   raise HTTPException(409,'测试引擎正在运行，请稍后重试')
  if old!=d.get('from') or (old and d.get('fromModel')!=st['model']):
   raise HTTPException(409,'当前模型已变化，请刷新后重试')
  prior=(old,st['model'],st['actual'],st['dflash']) if old else None
  target=None
  if k:
   if k=='om' and not om_installed:raise HTTPException(409,'当前运行环境未安装 oMLX')
   name=d.get('model')
   available=engine.catalog()[k]
   if not isinstance(name,str) or name not in library[k] or name not in available:
    raise HTTPException(400,'未找到本地模型')
   n=d.get('context')
   enable=d.get('dflash',False)
   if type(n)!=int or n not in engine.sizes or type(enable)!=bool:
    raise HTTPException(400,'上下文或加速参数无效')
   if enable and not (available[name]['compatible'] and engine.draft_ready()):
    raise HTTPException(409,'模型不兼容或缺少 DFlash 2 权重')
   target=(k,name,n,enable)
  if prior==target:raise HTTPException(409,'当前配置没有变化')
  busy='切换中' if old and k else '启动中' if k else '停止中'
  log(busy+' '+str(k or old))
  threading.Thread(target=change,args=(prior,target),daemon=True).start()
  return {'ok':True}
@app.post('/chat')
def chat(d:dict):
 global talk
 with lock:
  st=state();k=st['current']
  if talk or busy or not st['ready'] or k!=d.get('mode') or k not in native or d.get('model')!=st['model']:raise HTTPException(409,'模型未就绪或已切换')
  msgs=d.get('messages',[])
  if not msgs or any(m.get('role') not in ('user','assistant') or not isinstance(m.get('content'),str) for m in msgs):raise HTTPException(400,'消息格式错误')
  talk=True
 async def stream():
  global talk
  try:
   async with httpx.AsyncClient(trust_env=False,timeout=1800) as c:
    async with c.stream('POST',mlx+'/v1/chat/completions',json=dict(model=st['model'],messages=msgs,stream=True,max_tokens=4096)) as r:
     r.raise_for_status()
     async for line in r.aiter_lines():
      if line.startswith('data: ') and line!='data: [DONE]':
       for x in json.loads(line[6:]).get('choices',[]):
        yield x.get('delta',{}).get('content') or ''
  except Exception as e:yield '请求失败 · '+str(e)[:150]
  finally:talk=False
 return StreamingResponse(stream(),media_type='text/plain',headers={'X-Content-Type-Options':'nosniff'})
if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=8765,access_log=False)
