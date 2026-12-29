from omlx.cli import main
from omlx.scheduler import Scheduler as S
from omlx.request import Request as R
import sys,os
def report(req,stage,n):
 if req is not None:
  print('[local]',id(req),stage,req.num_prompt_tokens,n,file=sys.stderr,flush=True)
add=S.add_request
def enqueue(self,request):
 r=add(self,request)
 report(request,'p',0)
 return r
progress=S._on_prompt_progress
def update(self,updates):
 for uid,processed,total in updates:
  req=self.requests.get(self.uid_to_request_id.get(uid))
  if req is not None and total:
   cached=req.cached_tokens or 0
   report(req,'p',cached+(req.num_prompt_tokens-cached)*processed//total)
 return progress(self,updates)
emit=R.append_output_token
def token(self,token_id):
 r=emit(self,token_id)
 report(self,'d',self.num_output_tokens)
 return r
finish=S._cleanup_finished
def cleanup(self,finished_ids):
 for rid in finished_ids:report(self.requests.get(rid),'end',0)
 return finish(self,finished_ids)
abort=S.abort_request
def cancel(self,request_id,*args,**kwargs):
 req=self.requests.get(request_id)
 r=abort(self,request_id,*args,**kwargs)
 if r:report(req,'end',0)
 return r
S.add_request=enqueue
S._on_prompt_progress=update
R.append_output_token=token
S._cleanup_finished=cleanup
S.abort_request=cancel
sys.exit(main())
