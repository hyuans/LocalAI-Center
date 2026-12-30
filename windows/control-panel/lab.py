"""Request-only tuning for the currently loaded Seppia model."""
import json,time,secrets,threading
from pathlib import Path
import buddy

FILE=Path(__file__).with_name('tuning-v1.json')
STOP=threading.Event()
SYSTEM='你是严谨的编程助手，擅长维护旧代码和解析旧游戏资源。按要求精确输出。提交前在内部核对边界条件、空输入、数值范围、符号位、字节序、截断数据与越界。不要忽略错误。检查函数签名和变量名，工具调用遵守参数定义。'
def profile(name,t,p,eff='none',budget=0,system=''):
    params=dict(temperature=t,top_p=p,reasoning_effort=eff)
    if budget:params['thinking_budget_tokens']=budget
    return dict(name=name,params=params,system=system)
PROFILES={
    'base':profile('原始对照',0,1),
    'sample':profile('低温采样',.2,.9),
    'expert':profile('编程与解包',0,1,system=SYSTEM),
    'mix':profile('低温 + 编程提示',.2,.9,system=SYSTEM),
    'low':profile('轻量思考',.2,.9,'low',384),
    'medium':profile('中等思考',.2,.9,'medium',768),
    'high':profile('深度思考',.4,.95,'high',1536)
}
# Preserve the original benchmark's server-default top_p.
PROFILES['base']['params'].pop('top_p')
PROFILES['expert']['params'].pop('top_p')
info=dict(running=False,message='准备就绪')
def status():
    data=json.loads(FILE.read_text(encoding='utf8')) if FILE.exists() else {}
    return dict(**info,profiles=PROFILES,data=data)
def validate(body):
    ids=body.get('ids')
    rounds=body.get('rounds',2)
    if type(rounds)!=int or not 1<=rounds<=3 or not isinstance(ids,list) or not ids or len(ids)>8 or not all(isinstance(k,str) and (k in PROFILES or k=='custom') for k in ids) or len(set(ids))!=len(ids):
        raise ValueError('请选择有效的方案和轮数')
    profiles={k:PROFILES.get(k) for k in ids}
    if 'custom' in ids:
        c=body.get('custom')
        if not isinstance(c,dict):raise ValueError('缺少自定义配置')
        t,p,e,n,s=[c.get(k) for k in ('temperature','top_p','effort','budget','system')]
        if not (type(t) in (float,int) and 0<=t<=2 and type(p) in (float,int) and 0<p<=1 and e in ('none','low','medium','high') and type(n)==int and 128<=n<=4096 and isinstance(s,str) and len(s)<=1500):
            raise ValueError('温度 0–2，Top P 大于 0 且不超过 1，思考预算 128–4096，提示词最多 1500 字')
        profiles['custom']=profile('自定义',t,p,e,n if e!='none' else 0,s)
    return profiles,rounds

class Cancelled(Exception):pass
def prepare():
    STOP.clear()
    info.update(running=True,message='准备评测')
def save(data):
    tmp=FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    tmp.replace(FILE)
def run(job,snapshot,state,halt):
    profiles,rounds=job
    done=0
    total=len(profiles)*rounds
    data=dict(start=time.strftime('%Y-%m-%d %H:%M'),profiles=profiles,rounds=rounds,runs=[],errors=[])
    try:
        import quickjs
        snap=snapshot()
        model=next((m for m in snap['models'] if m['id']=='seppia-heretic'),None)
        if not model or model['context']<65536:raise ValueError('需要至少 64K 上下文，建议 128K 以上')
        data.update(model=model['name'],context=model['context'])
        def step(msg):
            if STOP.is_set() or halt.is_set():raise Cancelled()
            info['message']=f'{done+1}/{total} · {cfg["name"]} · {msg}'
        for r in range(rounds):
            for k in list(profiles)[::1 if r%2==0 else -1]:
                cfg=profiles[k]
                step('确认模型')
                if snapshot()['active']!=model['id']:raise ValueError('请先启动 Seppia Qwen4 Heretic v3')
                if done==0 and FILE.exists():
                    FILE.with_suffix('.previous.json').write_bytes(FILE.read_bytes())
                state['operation']='推理优化实验'
                try:
                    result=buddy.evaluate(dict(model,profile=cfg,trial=secrets.token_hex(4)),step)
                    rows=result['answers']
                    if not all(x.get('seconds') for x in rows):
                        raise ValueError('工具或长文接口返回错误')
                    result.update(key=k,round=r+1,elapsed=round(sum(x['seconds'] for x in rows),3),
                                  thinking=sum(x.get('thought',False) for x in rows),
                                  limited=sum(x.get('finish')=='length' for x in rows))
                    data['runs'].append(result)
                except Cancelled:raise
                except Exception as exc:
                    data['errors'].append(f'{cfg["name"]} 第 {r+1} 轮 · {exc}')
                done+=1
                save(data)
        info['message']=f'已完成 {len(data["runs"])}/{total} 组'
    except Cancelled:
        info['message']='已取消，已完成的成绩保留'
    except Exception as exc:
        info['message']=str(exc)
        state['error']=str(exc)
    finally:
        info['running']=False
        state['notice']=info['message']
