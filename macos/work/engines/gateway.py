"""在固定的本地接口转发请求。仅在控制中心启动新引擎时使用。"""
import asyncio,threading,collections,sys,time,socket,re
import engine,httpx,uvicorn
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,StreamingResponse,Response
from contextlib import asynccontextmanager
k=sys.argv[1];n=int(sys.argv[2])
addr=engine.url(k)
model=sys.argv[4]
ports=(8097,18089) if engine.alias(k,model) else (8097,)
counter=0
proc=None
mid=None
jobs={}
local_metrics=False
flash=k=='mo' and sys.argv[3]=='on'
loaded=threading.Event()
if k in ('mo','om'):
 sys.path.insert(0,str(engine.home))
 import numeric
 def read():
  global local_metrics
  for line in proc.stdout:
   if b'DFlash 2 loaded from' in line:loaded.set()
   if b'DFlash' in line or b'Fatal:' in line or b' spec=' in line:
    sys.stderr.buffer.write(line);sys.stderr.flush()
   if line.startswith(b'[local] '):
    local_metrics=True
    try:
     _,i,stage,total,value=line.decode().split()
     info=jobs.setdefault(i,dict(prefill_started_at=time.perf_counter(),generated_tokens=0))
     if stage=='p':numeric.safe(info,'prefill',int(value),int(total))
     if stage=='d':
      if info['generated_tokens']==0:numeric.safe(info,'ready',0,int(total))
      info['generated_tokens']=int(value)
      numeric.safe(info,'decode',0,int(total))
     if stage=='end':
      numeric.safe(info,'finished',0,int(total))
      jobs.pop(i,None)
    except Exception:pass
   elif k=='mo' and not local_metrics and line.startswith((b'[batch-req]',b'[req]')):
    try:
     fields=dict(re.findall(r'(\w+)=([0-9.]+)',line.decode()))
     speed=float(fields.get('eff_decode',fields.get('decode',0)))
     duration=float(fields['total'])/1000 if 'total' in fields else float(fields['ttft'])/1000+max(0,int(fields['gen'])-1)/max(.001,speed)
     ttft=float(fields['ttft'])/1000
     count=int(fields['prompt'])
     now=time.perf_counter()
     with numeric.lock:
      numeric.rows.appendleft(dict(start=now-duration,last=now,wall=time.time()-duration,first=now-duration+ttft,ttft=ttft,stage='finished',done=count,total=count,out=int(fields['gen']),rate=count/max(ttft,.001),speed=speed,samples=collections.deque()))
    except (KeyError,ValueError):pass
   elif b'ERROR' in line:sys.stderr.buffer.write(line);sys.stderr.flush()
@asynccontextmanager
async def session(app):
 global proc,mid
 try:
  if k in ('mo','om'):numeric.serve(n,k)
  proc=engine.launch(k,n,model,flash=flash,pipe=k in ('mo','om'))
  if k in ('mo','om'):threading.Thread(target=read,daemon=True).start()
  mid=await asyncio.to_thread(engine.wait,proc,k,model)
  if flash and not await asyncio.to_thread(loaded.wait,2):raise RuntimeError('DFlash 2 未加载')
  async with httpx.AsyncClient(trust_env=False,timeout=1800) as client:
   app.state.client=client
   yield
 finally:
  if proc is not None:engine.end(proc)
app=FastAPI(lifespan=session,docs_url=None,redoc_url=None,openapi_url=None)
@app.get('/health')
def status():
 return dict(engine=k,dflash=loaded.is_set(),model_ready=proc.poll() is None,active=counter,input_limit=n,model=mid)
@app.get('/v1/models')
def models():return {'object':'list','data':[{'id':model,'object':'model','owned_by':'local','context_length':n+4096,'max_model_len':n+4096}]}
@app.post('/v1/chat/completions')
async def chat(req:Request):
 global counter
 if req.headers.get('host') not in [f'{h}:{p}' for p in ports for h in ('localhost','127.0.0.1')] or req.headers.get('origin') not in [None,'http://127.0.0.1:8097']:return Response(status_code=403)
 d=await req.json()
 if d.get('model') not in (model,mid):return Response(status_code=404)
 d['model']=mid
 counter+=1
 try:
  c=app.state.client
  upstream=await c.send(c.build_request('POST',addr+'/v1/chat/completions',json=d),stream=True)
 except Exception:
  counter-=1
  return JSONResponse({'error':'本地推理服务连接失败'},502)
 async def chunks():
  global counter
  try:
   async for b in upstream.aiter_bytes():yield b
  finally:
   await upstream.aclose()
   counter-=1
 return StreamingResponse(chunks(),status_code=upstream.status_code,media_type=upstream.headers.get('content-type','application/json'))
sockets=[socket.create_server(('127.0.0.1',port)) for port in ports]
uvicorn.Server(uvicorn.Config(app,access_log=False,timeout_graceful_shutdown=8)).run(sockets=sockets)
