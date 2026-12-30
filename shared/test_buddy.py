import unittest
from unittest.mock import patch
import buddy

class BuddyTests(unittest.TestCase):
    def test_limits(self):
        for body in ('while(true){}','return require("fs")','return process.env'):
            self.assertEqual(buddy.check_js('function solve(){'+body+'}',[([],1)])[0],0)

    def test_pack(self):
        code="""function solve(b,size){
        let out=[];
        if(b.length%6)return null;
        for(let i=0;i<b.length;i+=6){
            let off=(b[i]|b[i+1]<<8|b[i+2]<<16|b[i+3]<<24)>>>0;
            let len=b[i+4]+256*b[i+5];
            if(off+len>size)return null;
            out.push([off,len])
        } return out}"""
        self.assertEqual(buddy.check_js(code,buddy.CODE[6][2])[0],1)
        self.assertLess(buddy.check_js(code.replace('>>>0',''),buddy.CODE[6][2])[0],1)

    def test_partial(self):
        cases=[([1],1),([2],3)]
        self.assertEqual(buddy.check_js("function solve(n){return n}",cases)[0],.5)

    def test_tool_and_retrieval(self):
        def fake(m,p,n,tools=False):
            calls=[]
            answer='function solve(){return null}'
            if tools:
                calls=[dict(function=dict(name='read_lines',arguments='{}'))]
            if 'manifest/' in p:
                answer='{"absolute":4480}'
            return dict(calls=calls,answer=answer,rate=22,tokens=55)
        with patch.object(buddy,'request',fake):
            result=buddy.evaluate(dict(name='mock',engine='test',context=131072),lambda _:None)
        self.assertEqual(result['grades']['工具'],6.25)
        self.assertEqual(result['grades']['长文'],10)
        self.assertEqual(len(result['answers']),15)
if __name__=='__main__':unittest.main()
