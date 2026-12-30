"""Test one already running local OpenAI-compatible model."""
import argparse
import json
from pathlib import Path
from benchmark import evaluate,local

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8097)
    parser.add_argument('--engine',required=True)
    parser.add_argument('--suite',choices=('general','buddy'),default='general')
    parser.add_argument('--output',type=Path,default=Path.home()/'.localai-reports')
    args=parser.parse_args()
    with local.open(f'http://127.0.0.1:{args.port}/v1/models',timeout=5) as response:
        model=json.load(response)['data'][0]
    name=model['id']
    item=dict(engine=args.engine,name=name,model_name=name,port=args.port,context=model.get('context_length') or 0)
    run=evaluate
    if args.suite=='buddy':
        from buddy import evaluate as run
    result=run(item,print)
    args.output.mkdir(parents=True,exist_ok=True)
    file=args.output/('scores-buddy-v1.json' if args.suite=='buddy' else 'scores-v1.json')
    scores=json.loads(file.read_text(encoding='utf8')) if file.exists() else {}
    scores[result['name']]=result
    text=json.dumps(scores,ensure_ascii=False)
    file.write_text(text,encoding='utf8')
    page=Path(__file__).with_name('buddy.html' if args.suite=='buddy' else 'compare.html').read_text(encoding='utf8')
    page=page.replace('<script>','<script>window.report='+text.replace('<',r'\u003c')+';\n',1)
    report=args.output/('report-buddy.html' if args.suite=='buddy' else 'report.html')
    report.write_text(page,encoding='utf8')
    print(report)

if __name__=='__main__':
    main()
