import json,time,threading
from collections import deque
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from functools import wraps
import logging
lock=threading.Lock()
rows=deque(maxlen=64)
def observe(info,status,done,total,tps=None):
    now=time.perf_counter()
    start=info['prefill_started_at']
    with lock:
        r=next((r for r in rows if r['start']==start),None)
        if r is None:
            r=dict(start=start,wall=time.time(),samples=deque(maxlen=512),first=None,out=0,speed=0,rate=0)
            rows.appendleft(r)
        if status=='prefill':
            r.update(done=done,total=total,rate=done/max(.001,now-start))
        elif status=='ready':
            r.update(done=total,total=total,rate=tps or total/max(.001,now-start))
        else:
            if r['first'] is None:
                r['first']=now
                r['ttft']=now-(info.get('queued_at') or start)
            n=info['generated_tokens']
            q=r['samples']
            q.append((now,n))
            while len(q)>2 and q[1][0]<now-2:q.popleft()
            speed=(n-q[0][1])/max(.001,now-q[0][0])
            if status=='finished' and n>1:speed=(n-1)/max(.001,now-r['first'])
            r.update(out=n,speed=speed)
        r.update(stage=status,last=now)
def safe(*args):
    try:observe(*args)
    except Exception:logging.exception('MLX monitor')
def snapshot():
    now=time.perf_counter()
    with lock:
        summary=dict(in_flight=sum(r['stage'] not in ('finished','stopped') for r in rows),requests_completed=sum(r['stage']=='finished' for r in rows),requests_failed=0)
    with lock:
        data=[]
        for r in rows:
            if not summary['in_flight'] and r['stage'] not in ('finished','stopped') and now-r['last']>1:r['stage']='stopped'
            ended=r['stage'] in ('finished','stopped')
            d={k:v for k,v in r.items() if k not in ('samples','first','last')}
            d['elapsed']=(r['last'] if ended else now)-r['start']
            if not ended and now-r['last']>2:d['speed']=0
            data.append(d)
    return dict(rows=data,active=summary['in_flight'],completed=summary['requests_completed'],failed=summary['requests_failed'],loading=False)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8098','localhost:8098'):return self.send_error(403)
        if self.path=='/':
            body=page
            mime='text/html'
        elif self.path=='/live':
            body=json.dumps(snapshot()).encode()
            mime='application/json'
        else:return self.send_error(404)
        self.send_response(200)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
def serve(n,k):
 global page
 page=(Path(__file__).parent.parent/'monitor.html').read_text().replace('MLX-VLM','mometal' if k=='mo' else 'oMLX').replace('256K',str(n//1024)+'K').encode()
 server=ThreadingHTTPServer(('127.0.0.1',8098),Handler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
