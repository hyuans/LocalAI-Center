from pathlib import Path
import os,subprocess as sp,time,json,signal,httpx
home=Path(__file__).resolve().parent
root=home.parents[1]
model='Qwen4-35B-A3B-Unbound-MLX-4bit'
ports={'mt':8111,'mo':8112,'om':8113}
def url(k):return 'http://127.0.0.1:'+str(ports[k])
def args(k,n):
 bind=['--host','127.0.0.1','--port',str(ports[k])]
 path=str(home/'weights'/model)
 if k=='mt':path=str(home/'mt-unbound');return [str(home/'.mt/bin/mtplx'),'serve','--model',path,*bind,'--context-window',str(n+4096),'--ssd-session-cache','off','--fan-mode','default','--no-auth']
 if k=='mo':return [str(home/'mometal/build/mometal'),'serve',path,*bind,'--max-seq',str(n+4096),'--no-dflash']
 if k=='om':
  d=home/'settings'
  (d/'model_settings.json').write_text(json.dumps(dict(version=1,models={model:dict(max_context_window=n+4096,is_pinned=True,mtp_enabled=True,qwen4_ple_ssd_offload=True,model_type_override='vlm')})))
  return [str(root/'runtime/bin/python3'),'-Es',str(home/'om_loader.py'),'serve','--base-path',str(d),'--model-dir',str(home/'weights'),*bind,'--no-cache','--no-hf-cache','--max-concurrent-requests','1','--headless']
def launch(k,n,pipe=False):
 with open(home/(k+'.run'),'w') as f:
  return sp.Popen(args(k,n),stdout=sp.PIPE if pipe else f,stderr=sp.STDOUT if pipe else f,cwd=home/'mometal' if k=='mo' else home,env=dict(os.environ,MTPLX_FLIGHT_TEXT='off',HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false'),start_new_session=True)
def wait(p,k):
 with httpx.Client(trust_env=False,timeout=3) as c:
  for _ in range(240):
   if p.poll()!=None:raise RuntimeError('exit '+str(p.returncode))
   try:
    ids=c.get(url(k)+'/v1/models').json()['data']
    if ids:return ids[0]['id']
   except Exception:pass
   time.sleep(1)
 raise TimeoutError('not ready')
def end(p):
 if p.poll() is None:
  p.terminate()
  try:p.wait(timeout=35)
  except sp.TimeoutExpired:p.kill();p.wait()
