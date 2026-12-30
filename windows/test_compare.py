import unittest,sys,threading,tempfile
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parent
sys.path[:0]=[str(base/'control-panel'),str(base.parent/'shared')]
import benchmark,benchhub

class Tests(unittest.TestCase):
    def test_quality(self):
        self.assertEqual(len(benchmark.tests),10)
        self.assertTrue(benchmark.correct('{"b":1,"a":2}',{'a':2,'b':1}))
        self.assertFalse(benchmark.correct('[true]',[1]))
        self.assertFalse(benchmark.correct('答案是 B','B'))
    def test_median(self):
        def fake(m,p,n):
            return dict(tokens=100,rate={s:r for s,r in zip(benchmark.speed,[10,80,30])}.get(p),answer='x')
        with patch.object(benchmark,'ask',fake):
            result=benchmark.evaluate(dict(engine='A',name='M',context=8192),lambda _:None)
            self.assertEqual(result['rate'],30)
            self.assertEqual(result['quality'],0)
    def test_restore(self):
        for mode in ['pass','cancel','error']:
            changes=[]
            def snapshot():
                return dict(active=changes[-1] if changes else 'A',phase='running',models=[dict(id=k,name=k,engine='test') for k in 'AB'])
            def evaluate(m,step):
                if mode=='cancel':benchhub.cancel.set()
                if mode=='error':raise ValueError('failed')
                step('check')
                return dict(rate=10)
            with tempfile.TemporaryDirectory() as d,patch.object(benchhub,'file',Path(d)/'test.json'),patch.object(benchhub,'evaluate',evaluate):
                benchhub.prepare()
                benchhub.run(['B'],snapshot,changes.append,self.fail,{},threading.Event())
                self.assertEqual(changes,['B','A'])
                self.assertEqual(bool(benchhub.saved()),mode=='pass')
                self.assertEqual(bool(benchhub.info['errors']),mode=='error')
if __name__=='__main__':unittest.main()
