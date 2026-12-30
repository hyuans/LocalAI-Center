from pathlib import Path
from unittest.mock import patch
import tempfile,threading,sys,unittest

base=Path(__file__).resolve().parent
sys.path[:0]=[str(base/'control-panel'),str(base.parent/'shared')]
import lab

class Tests(unittest.TestCase):
    def test_range(self):
        for args in [dict(ids=[]),dict(ids=['missing']),dict(ids=['base']*2),
                     dict(ids=['base'],rounds=4),dict(ids=['custom'],custom={'temperature':3})]:
            with self.assertRaises(ValueError):lab.validate(args)
        profiles,_=lab.validate(dict(ids=['custom'],custom=dict(temperature=.3,top_p=.8,effort='none',budget=256,system='test')))
        self.assertNotIn('thinking_budget_tokens',profiles['custom']['params'])

    def test_sweep(self):
        setup=dict(id='seppia-heretic',name='Qwen4',context=262144)
        def status():return dict(active=setup['id'],models=[setup])
        def evaluate(m,step):
            step('check')
            return dict(answers=[dict(seconds=1)]*15)
        for stop in (False,True):
            with tempfile.TemporaryDirectory() as folder,patch.object(lab,'FILE',Path(folder)/'tuning.json'),patch.object(lab.buddy,'evaluate',evaluate):
                lab.prepare()
                if stop:lab.STOP.set()
                lab.run(lab.validate(dict(ids=['base','low'])),status,{},threading.Event())
                result=lab.status()
                self.assertFalse(result['running'])
                runs=result['data'].get('runs',[])
                self.assertEqual([x['key'] for x in runs],[] if stop else ['base','low','low','base'])
                if runs:self.assertEqual(runs[0]['elapsed'],15)
if __name__=='__main__':unittest.main()
