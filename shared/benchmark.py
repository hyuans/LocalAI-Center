import time,json,statistics,re
from urllib.request import Request,build_opener,ProxyHandler
from suite import tests,speed
local=build_opener(ProxyHandler({}))

def correct(answer,target):
    a=re.sub(r'<think>.*?</think>','',answer,flags=re.S).strip()
    if isinstance(target,str):return a==target
    try:
        return json.dumps(json.loads(a),sort_keys=True)==json.dumps(target,sort_keys=True)
    except ValueError:return False
def check_content(text,target):
    if correct(text,target):return True
    a=re.sub(r'<think>.*?</think>','',text,flags=re.S).strip()
    fenced=re.findall(r'```(?:json)?\s*([\s\S]*?)```',a,re.I)
    if len(fenced)==1 and correct(fenced[0],target):return True
    first=a.splitlines()[0] if a else ''
    return correct(re.sub(r'^(?:打印结果|答案|结果)\s*[:：]\s*','',first.replace('**','')).strip('` 。'),target)

def grade(answers):
    for x in answers:
        x['ok']=check_content(x['answer'],x['expected'])
        x['strict']=correct(x['answer'],x['expected'])
    accuracy=100*sum(x['ok'] for x in answers)/len(answers)
    strict=100*sum(x['strict'] for x in answers)/len(answers)
    return dict(quality=.8*accuracy+.2*strict,accuracy=accuracy,strict=strict)

def ask(m,p,n):
    data=dict(model=m['model_name'],temperature=0,max_tokens=n,reasoning_effort='none',messages=[dict(role='user',content=p)])
    req=Request('http://127.0.0.1:%d/v1/chat/completions'%m['port'],json.dumps(data).encode(),{'Content-Type':'application/json'})
    t=time.perf_counter()
    with local.open(req,timeout=120) as f:d=json.load(f)
    elapsed=time.perf_counter()-t
    answer=d['choices'][0]['message'].get('content') or ''
    count=d.get('usage',{}).get('completion_tokens',0)
    return dict(prompt=p,answer=answer,tokens=count,seconds=round(elapsed,3),rate=round(count/elapsed,2))
def evaluate(m,step):
    step('预热')
    ask(m,'列举十种水果。',32)
    samples=[]
    for i,p in enumerate(speed):
        step('测速 %d / %d'%(i+1,len(speed)))
        x=ask(m,p,256)
        if x['tokens']<64 or not x['answer'].strip():raise ValueError('测速输出不足或缺少 token 统计')
        samples.append(x)
    answers=[]
    for i,(p,target) in enumerate(tests):
        step('答题 %d / %d'%(i+1,len(tests)))
        x=ask(m,p,192)
        x.update(expected=target,ok=correct(x['answer'],target))
        answers.append(x)
    step('保存成绩')
    return dict(name=m['engine']+' / '+m['name'],context=m['context'],date=time.strftime('%Y-%m-%d %H:%M'),samples=samples,answers=answers,rate=statistics.median(x['rate'] for x in samples),**grade(answers))
