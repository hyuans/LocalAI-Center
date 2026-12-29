"""使用临时目录和模拟进程验证模型切换，不动真实服务。"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

source = Path(__file__).resolve().parents[1] / 'work'
sandbox = tempfile.TemporaryDirectory()
root = Path(sandbox.name)
for name in ('center/server.py', 'engines/engine.py'):
    dest = root / 'work' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source / name, dest)
sys.path.insert(0, str(root / 'work/center'))
import server as s
from server import engine as e


def create_model(name, qwen=False):
    path = e.home / 'weights' / name
    path.mkdir(parents=True, exist_ok=True)
    cfg = dict(model_type='qwen4_moe' if qwen else 'other',
               text_config=dict(hidden_size=2048, num_hidden_layers=40,
                                num_experts=256, vocab_size=248320))
    (path / 'config.json').write_text(json.dumps(cfg))
    (path / 'model.safetensors').touch()


create_model(e.standard, True)
create_model(e.alternate, True)
create_model('中文 模型')
for part in (1, 2):
    (e.home / f'weights/test-{part:05d}-of-00002.gguf').touch()
s.library = e.catalog()
e.draft.mkdir()
for f in ('config.json', 'model.safetensors'):
    (e.draft / f).touch()


class Models(unittest.TestCase):
    def setUp(self):
        s.settings = {'mo': 65536, 'other': 'keep'}
        s.busy = ''
        s.talk = False

    def test_catalog(self):
        self.assertEqual(len(s.library['mo']), 4)
        self.assertEqual(len(s.library['om']), 3)
        self.assertFalse(s.library['om'][e.standard]['compatible'])
        self.assertFalse(s.library['mo']['中文 模型']['compatible'])
        self.assertEqual(s.selected('mo'), e.standard)

    def test_independent_preferences(self):
        s.save('mo', e.alternate, 262144, True)
        s.save('mo', '中文 模型', 16384, False)
        s.save('om', e.alternate, 32768, False)
        s.settings = json.loads(s.prefs.read_text())
        self.assertEqual(s.settings['other'], 'keep')
        self.assertEqual(s.selected('mo'), '中文 模型')
        mo = {m['id']: m for m in s.profiles('mo')}
        self.assertEqual(mo[e.standard]['context'], 65536)
        self.assertTrue(mo[e.alternate]['dflash'])
        self.assertEqual(mo[e.alternate]['context'], 262144)
        self.assertFalse(mo['中文 模型']['dflash'])
        self.assertEqual(mo['中文 模型']['context'], 16384)
        self.assertFalse(any(x['dflash'] for x in s.profiles('om')))

    def test_arguments(self):
        args = e.args('mo', 262144, e.alternate, True)
        self.assertIn('266240', args)
        self.assertIn('--invariant', args)
        self.assertEqual(args[args.index('--dflash') + 1], str(e.draft))
        stock = e.args('mo', 65536, e.standard)
        self.assertIn('--no-dflash', stock)
        self.assertNotIn('--invariant', stock)
        for model in ('../outside', '中文 模型', 'test-00001-of-00002.gguf'):
            with self.assertRaises(ValueError):
                e.args('mo', 8192, model, True)

    def test_preflight_and_busy(self):
        req = dict(target='mo', model=e.standard, context=65536, dflash=True,
                   fromModel=e.standard, **{'from': 'mo'})
        st = dict(current='mo', actual=65536, model=e.standard, dflash=False,
                  ready=True, active=0)
        with patch.object(s, 'state', return_value=st), patch.object(s.threading, 'Thread') as spawn:
            with patch.object(e, 'draft_ready', return_value=False), self.assertRaises(HTTPException):
                s.control(req)
            for updates in [dict(model='../x'), dict(model='中文 模型'), dict(dflash='on'), dict(fromModel='stale')]:
                with self.assertRaises(HTTPException):
                    s.control({**req, **updates})
            st['active'] = 1
            with self.assertRaises(HTTPException):
                s.control(req)
            spawn.assert_not_called()
            st['active'] = 0
            s.control(req)
            spawn.assert_called_once()

    def test_restore_previous_model(self):
        old = ('mo', e.alternate, 262144, True)
        new = ('mo', '中文 模型', 32768, False)
        with patch.object(s, 'unload'), patch.object(s, 'process', return_value=(None, '')), \
             patch.object(s, 'start', side_effect=[RuntimeError(), None]) as start:
            s.change(old, new)
            self.assertEqual([c.args for c in start.call_args_list], [new, old])
            self.assertNotIn('profiles', s.settings)
            self.assertFalse(s.busy)


if __name__ == '__main__':
    unittest.main()
