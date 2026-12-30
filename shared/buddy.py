"""Local coding workload. Only synthetic inputs, no host tools."""
import json,re,statistics,time
from urllib.error import HTTPError
from urllib.request import Request
from benchmark import local

# Each example consists of the argument array and the expected return value.
CODE=[
('编程','合并乱序半开区间，重叠或相邻都合并，返回按起点升序的区间数组。参数为一个区间数组。',
 [([[]],[]),([[[7,9],[1,4],[3,5],[5,7]]],[[1,9]]),([[[-5,-2],[0,4],[-4,-3]]],[[-5,-2],[0,4]]),([[[1,10],[2,3],[7,9]]],[[1,10]])]),
('编程','实现稳定拓扑排序。参数 nodes 为互异字符串数组，edges 每项 [a,b] 表示 a 必须先于 b。每一步从可选项中选 nodes 中最靠前者。重复边忽略，有环返回 null。',
 [([['a','b','c'],[['b','a']]],['b','a','c']),([['x'],[['x','x']]],None),([['c','a','b'],[['a','c'],['a','c']]],['a','c','b']),([[],[]],[])]),
('编程','实现 LRU，参数为 capacity 非负整数和 ops 数组。["put",key,value] 新增或更新，["get",key] 读并刷新，返回所有 get 的结果数组，未命中为 -1。key 为字符串，值为整数。',
 [([0,[['put','a',1],['get','a']]],[-1]),([2,[['put','a',0],['put','b',2],['get','a'],['put','c',1],['get','b'],['get','c']]],[0,-1,1]),([1,[['put','a',1],['put','a',3],['get','a']]],[3]),([2,[['get','x']]],[-1])]),
('修复','修复二分查找，参数为非降序整数数组 a 和目标 x，返回第一个 >=x 的下标，无则返回长度。原代码 function solve(a,x){let l=0,r=a.length-1;while(l<r){let m=(l+r)>>1;if(a[m]<=x)l=m;else r=m-1}return l}',
 [([[],1],0),([[2,2,3],2],0),([[1,4,4],4],1),([[1,3],9],2),([[1,3],2],1)]),
('修复','修复路径规范化，参数是用 / 分隔的相对路径，忽略空段与 .，.. 回退一层，越过根目录或绝对路径返回 null，空结果返回空字符串。原代码 function solve(p){return p.split("/").filter(x=>x&&x!==".").join("/")}',
 [(['a/../b//c'],'b/c'),(['../a'],None),(['/x'],None),(['a/..'],''),(['a/./b'],'a/b')]),
('修复','修复按 Unicode 码点计数的字符串截断。参数 s 和非负整数 n。最多保留前 n 个码点，只有实际截断才追加单字符 …。原代码 function solve(s,n){return s.slice(0,n)+"…"}',
 [(['猫🐟鱼',2],'猫🐟…'),(['ab',2],'ab'),(['',0],''),(['abc',0],'…'),(['🐟',5],'🐟')]),
('解包','老游戏 PAK 索引记录为 6 字节。参数 bytes 为普通字节数组，fileSize 为包总长度。连续记录由 uint32LE 绝对偏移和 uint16LE 长度组成。返回 [[偏移,长度],...]。记录不完整或区间超出文件则整个返回 null。允许零长度和恰好到末尾。',
 [([[0,1,0,0,2,0],258],[[256,2]]),([[1,0,0,128,0,0],2147483649],[[2147483649,0]]),([[1,0,0],20],None),([[7,0,0,0,2,0],8],None),([[0,0,0,0,1,0,1,0,0,0,0,1],257],[[0,1],[1,256]])]),
('解包','修复像素 RLE 解码函数，参数普通字节数组 a 和最大输出长度 limit。控制字 c<128 时复制后面 c+1 个字节，否则重复下一个字节 (c&127)+1 次。输入截断或输出超限返回 null，否则返回普通数组。旧代码误把计数当成 c&127 且没有边界检查。',
 [([[0,9,130,7],4],[9,7,7,7]),([[2,1,2],4],None),([[128],1],None),([[255,1],127],None),([[128,5],1],[5]),([[],0],[])]),
('解包','旧游戏资源表使用相对偏移并按 16 字节对齐。参数 base 是数据区绝对起点，sizes 是每条资源字节长度数组，end 是文件总字节数。第一条从 base 开始，以后每条相对 base 向上对齐，最后不补齐。返回绝对起点数组，有越界返回 null。均为非负整数。',
 [([3,[1,16,2],37],[3,19,35]),([5,[16,0,1],22],[5,21,21]),([0,[3,2],17],None),([9,[],9],[]),([7,[17,1],40],[7,39])])
]

def check_js(text,cases):
    import quickjs
    body=re.sub(r'<think>.*?</think>','',text,flags=re.S)
    blocks=re.findall(r'\x60{3}(?:js|javascript)?\s*([\s\S]*?)\x60{3}',body,re.I)
    code=next((s for s in blocks if 'solve' in s),body).strip()
    passed=0
    failures=[]
    for i,(args,want) in enumerate(cases,1):
        ctx=quickjs.Context()
        ctx.set_time_limit(.15)
        ctx.set_memory_limit(12*1024*1024)
        ctx.set_max_stack_size(256*1024)
        prefix=f'用例 {i}  参数 {json.dumps(args,ensure_ascii=False)}  期望 {json.dumps(want,ensure_ascii=False)}'
        try:
            raw=ctx.eval('"use strict";\n'+code+'\n;JSON.stringify(solve(...'+json.dumps(args)+'))')
            if isinstance(raw,str) and len(raw)<=16384 and json.dumps(json.loads(raw))==json.dumps(want):
                passed+=1
            else:failures.append(prefix+'  实际 '+str(raw)[:150])
        except Exception as exc:failures.append(prefix+'  异常 '+str(exc).split('\n')[0][:90])
    return passed/len(cases),'\n'.join([f'{passed}/{len(cases)} 通过',*failures])

TOOLS=[
('打开 src/pak.js 从第 40 行开始的 15 行。','read_lines',dict(path='src/pak.js',start=40,count=15)),
('在目录 lib 下查找字符串 decodeRLE，限定扩展名 js。','search_code',dict(directory='lib',query='decodeRLE',extension='js')),
('只运行 tests/pak.js 中名为 truncated 的用例。','run_test',dict(path='tests/pak.js',name='truncated')),
('读取 assets/intro.pak 偏移 0x120 处的 32 字节。','read_bytes',dict(path='assets/intro.pak',offset=288,length=32))]
SCHEMA=[dict(type='function',function=dict(name=name,description=name.replace('_',' '),parameters=dict(type='object',properties={k:dict(type='integer' if type(v)==int else 'string') for k,v in args.items()},required=list(args),additionalProperties=False))) for _,name,args in TOOLS]

def request(m,p,n,tools=False):
    profile=m.get('profile')
    if profile and len(p)>20000:
        p='// fixture '+m['trial']+'\n'+p
    body=dict(model=m['model_name'],temperature=0,reasoning_effort='none',max_tokens=n,messages=[dict(role='user',content=p)])
    if profile:
        body.update(profile['params'])
        if profile['system']:
            body['messages'].insert(0,dict(role='system',content=profile['system']))
        extra=body.get('thinking_budget_tokens',0)
        if extra:body['max_tokens']=max(512,n)+extra
    if tools:body.update(tools=SCHEMA,tool_choice='auto')
    req=Request(f"http://127.0.0.1:{m['port']}/v1/chat/completions",json.dumps(body).encode(),{'Content-Type':'application/json'})
    t=time.perf_counter()
    with local.open(req,timeout=300) as f:d=json.load(f)
    dt=time.perf_counter()-t
    msg=d['choices'][0]['message']
    usage=d.get('usage') or {}
    count=usage.get('completion_tokens',0)
    return dict(answer=msg.get('content') or '',calls=msg.get('tool_calls') or [],tokens=count,input=usage.get('prompt_tokens'),seconds=round(dt,3),rate=round(count/dt,2),thought=bool(msg.get('reasoning_content')),finish=d['choices'][0].get('finish_reason'))

def long_case(n):
    alias='forest' if n==500 else 'castle'
    group,base,idx,codec=('p17',4096,317,'rle') if n==500 else ('p93',8192,683,'raw')
    rows=[f'file sprites/{i}.cfg | group=q{i%79} | offset={i*13} | size={i%219} | codec=z{i%5}' for i in range(n)]
    rows[n//30]=f'manifest/{alias}: group={group}, entry={idx}'
    rows[n//2]=f'index/{group}: entry={idx} relative=384 size=91 codec={codec}'
    rows[n*9//10]=f'header/{group}: data_base={base}'
    task=f'从以上工程记录提取 {alias} 的 group、entry、absolute（data_base 加 relative）、size、codec。只输出一个 JSON 对象，数值用整数。'
    return '\n'.join(rows)+'\n'+task,dict(group=group,entry=idx,absolute=base+384,size=91,codec=codec)

def evaluate(m,step):
    import quickjs
    step('预热')
    request(m,'只回答 READY',32)
    rows=[]
    def record(category,p,x,score,detail):
        rows.append(dict(**x,category=category,prompt=p,score=round(100*score,2),detail=detail))
    for i,(cat,task,cases) in enumerate(CODE,1):
        step(f'{cat} · {i}/9')
        p='只输出一个完整 JavaScript 函数 solve，使用标准 ECMAScript，不用 Node、外部库或输入输出。不写解释。\n'+task
        x=request(m,p,1024)
        record(cat,task,x,*check_js(x['answer'],cases))
    for i,(task,name,args) in enumerate(TOOLS,1):
        step(f'工具调用 · {i}/4')
        try:
            x=request(m,'请调用且只调用一次最合适的工具，不要文字解释。'+task,384,True)
        except HTTPError as e:
            if e.code not in (400,422,501):raise
            x=dict(answer=f'工具接口 HTTP {e.code}',calls=[])
        calls=x['calls']
        fn=calls[0].get('function',{}) if len(calls)==1 else {}
        raw=fn.get('arguments',{})
        try:actual=json.loads(raw) if isinstance(raw,str) else raw
        except ValueError:actual=None
        same=fn.get('name')==name
        hit=json.dumps(actual,sort_keys=True)==json.dumps(args,sort_keys=True)
        record('工具',task,x,(.25+.75*hit) if same else 0,name+' '+json.dumps(args))
    for n in (500,2100):
        step(f'长上下文 · {n} 条记录')
        p,target=long_case(n)
        try:x=request(m,p,512)
        except HTTPError as e:
            if e.code not in (400,413,422):raise
            x=dict(answer=f'长输入 HTTP {e.code}',calls=[])
        objs=[]
        for obj in re.findall(r'\{[^{}]*\}',x['answer']):
            try:objs.append(json.loads(obj))
            except ValueError:pass
        obj=objs[-1] if objs else {}
        record('长文',p.splitlines()[-1],x,sum(obj.get(k)==v for k,v in target.items())/len(target),json.dumps(target))
    grades={k:round(statistics.mean(x['score'] for x in rows if x['category']==k),2) for k in ['编程','修复','解包','工具','长文']}
    rates=[x['rate'] for x in rows[:9] if x['tokens']>=32]
    if not rates:raise ValueError('缺少输出 token 数')
    step('保存成绩')
    return dict(name=m['engine']+' / '+m['name'],context=m['context'],date=time.strftime('%Y-%m-%d %H:%M'),answers=rows,rate=statistics.median(rates),quality=round(statistics.mean(grades.values()),2),grades=grades)
