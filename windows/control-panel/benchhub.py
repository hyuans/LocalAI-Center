from benchmark import evaluate
import json,threading
from pathlib import Path


file=Path(__file__).with_name('scores-v1.json')
cancel=threading.Event()
info=dict(running=False,message='等待开始',errors=[])
def saved(path=None):
    path=path or file
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
def status(suite="general"):
    return dict(**info,results=saved(file.with_name('scores-buddy-v1.json') if suite=='buddy' else file))
def prepare(suite="general"):
    cancel.clear()
    info.update(suite=suite,running=True,message='准备测试',errors=[])
class Interrupted(Exception):pass
def run(ids,snapshot,switch,stop,state,halt):
    run_test=evaluate
    dest=file
    changed=False
    done=0
    try:
        if info.get('suite')=='buddy':
            dest=file.with_name('scores-buddy-v1.json')
            try:
                import quickjs
            except ImportError as error:
                raise RuntimeError('请在面板 Python 环境中安装 quickjs-ng') from error
            from buddy import evaluate as run_test
        s=snapshot()
        if s['phase']=='loading' or (s['phase']=='running' and not s['active']):raise RuntimeError('请等待服务就绪')
        orig=s['active']
        models={m['id']:m for m in s['models']}
        order=sorted(ids,key=lambda k:k!=orig)
        def step(msg):
            if cancel.is_set() or halt.is_set():raise Interrupted()
            state['operation']='模型对比'
            info['message']=f'{i}/{len(ids)} · {m["engine"]} / {m["name"]} · {msg}'
        for i,k in enumerate(order,1):
            m=models[k]
            try:
                step('切换配置')
                if snapshot()['active']!=k:
                    changed=True
                    switch(k)
                step('检查服务')
                if snapshot()['active']!=k:raise ValueError('实际运行模型不匹配')
                result=run_test(m,step)
                if snapshot()['active']!=k:raise ValueError('运行模型已变化，已丢弃成绩')
                scores=saved(dest)
                scores[k]=result
                tmp=dest.with_suffix('.tmp')
                tmp.write_text(json.dumps(scores,ensure_ascii=False),encoding='utf8')
                tmp.replace(dest)
                done+=1
            except Interrupted:break
            except Exception as e:
                info['errors']=info['errors']+[m['engine']+' / '+m['name']+' · '+str(e)]
    except Exception as e:
        info['errors']=[str(e)]
    finally:
        if changed and not halt.is_set():
            info['message']='恢复测试前的服务状态'
            try:
                if orig:switch(orig)
                else:stop()
            except Exception as e:info['errors']=info['errors']+['恢复失败，请手动检查服务 '+str(e)]
        info.update(running=False,message=('已取消' if cancel.is_set() or halt.is_set() else '测试结束')+f' · 本轮完成 {done}/{len(ids)} 项')
        state['notice']=info['message']
