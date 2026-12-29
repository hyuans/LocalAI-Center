"""本机权重发现和启动参数。来自客户端的模型名必须先在目录清单中匹配。"""
from pathlib import Path
import json, os, re, subprocess as sp, time
import httpx

home = Path(__file__).resolve().parent
root = home.parents[1]
standard = 'Qwen4-35B-A3B-Unbound-MLX-4bit'
alternate = 'Qwen4-35B-A3B-abliterated-MLX-4bit'
draft = home / 'Qwen4-35B-A3B-Dflash2'
ports = {'mo': 8112, 'om': 8113}
sizes = (8192, 16384, 32768, 65536, 131072, 262144)


def url(k):
    return 'http://127.0.0.1:' + str(ports[k])


def draft_ready():
    return all((draft / f).is_file() for f in ('config.json', 'model.safetensors'))


def describe(path):
    """仅检查本地元数据。能否成功推理由所选引擎在加载时确认。"""
    if path.name.startswith(('.', '-')) or any(ord(c) < 32 for c in path.name):
        return None
    if path.is_file() and path.suffix.lower() == '.gguf':
        shard = re.search(r'-(\d+)-of-\d+\.gguf$', path.name, re.I)
        if not shard or int(shard[1]) == 1:
            return dict(format='GGUF', compatible=False, default=32768)
        return None
    if not (path / 'config.json').is_file() or not any(path.glob('*.safetensors')):
        return None
    try:
        cfg = json.loads((path / 'config.json').read_text())
        text = cfg.get('text_config') or cfg
        if not isinstance(text, dict) or 'dflash' in str(cfg.get('architectures', '')).lower():
            return None
        qwen = (cfg.get('model_type') in ('qwen4_moe', 'qwen4') and
                text.get('hidden_size') == 2048 and text.get('num_hidden_layers') == 40 and
                text.get('num_experts') == 256 and text.get('vocab_size') == 248320)
        cap = int(text.get('max_position_embeddings') or 0)
    except (ValueError, AttributeError, TypeError, OSError):
        return None
    default = 262144 if qwen else 32768
    if cap:
        default = max((n for n in sizes if n <= default and n + 4096 <= cap), default=sizes[0])
    return dict(format='MLX', compatible=qwen, default=default)


def catalog():
    weights = home / 'weights'
    result = {'mo': {}, 'om': {}}
    if weights.is_dir():
        for path in sorted(weights.iterdir()):
            item = describe(path)
            if item:
                result['mo'][path.name] = item
                if item['format'] == 'MLX':
                    result['om'][path.name] = dict(item, compatible=False)
    return result


def alias(k, model):
    return k == 'mo' and model == alternate


def runtime(model):
    patched = home / 'mometal-abliterated'
    return patched if model == alternate and patched.is_dir() else home / 'mometal'


def args(k, n, model, flash=False):
    item = catalog()[k].get(model)
    if not item or n not in sizes:
        raise ValueError('模型不存在或上下文无效')
    if flash and not (item['compatible'] and draft_ready()):
        raise ValueError('草稿模型缺失或与当前权重不匹配')
    bind = ['--host', '127.0.0.1', '--port', str(ports[k])]
    if k == 'mo':
        spec = ['--dflash', str(draft)] if flash else ['--no-dflash']
        flags = ['--invariant', '--ane-models', 'off', '--no-think'] if model == alternate else []
        return [str(runtime(model) / 'build/mometal'), 'serve', str(home / 'weights' / model),
                *bind, '--max-seq', str(n + 4096), '--model-name', model, *spec, *flags]

    settings = home / 'settings'
    settings.mkdir(exist_ok=True)
    path = settings / 'model_settings.json'
    cfg = json.loads(path.read_text()) if path.exists() else dict(version=1, models={})
    entry = cfg.setdefault('models', {}).setdefault(model, {})
    entry.update(max_context_window=n + 4096)
    entry.setdefault('is_pinned', model == standard)
    if model == standard:
        entry.update(mtp_enabled=True, qwen4_ple_ssd_offload=True, model_type_override='vlm')
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg))
    tmp.replace(path)
    return [str(root / 'runtime/bin/python3'), '-Es', str(home / 'om_loader.py'), 'serve',
            '--base-path', str(settings), '--model-dir', str(home / 'weights'), *bind,
            '--no-cache', '--no-hf-cache', '--max-concurrent-requests', '1', '--headless']


def launch(k, n, model, pipe=False, flash=False):
    env = dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
               TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    cwd = runtime(model) if k == 'mo' else home
    if alias(k, model) and (cwd / 'shaders').is_dir():
        env['MOMETAL_SHADER_OVERRIDE_DIR'] = str(cwd / 'shaders')
    with open(home / (k + '.run'), 'w') as f:
        return sp.Popen(args(k, n, model, flash), stdout=sp.PIPE if pipe else f,
                        stderr=sp.STDOUT if pipe else f, cwd=cwd, env=env, start_new_session=True)


def wait(p, k, model):
    with httpx.Client(trust_env=False, timeout=3) as client:
        for _ in range(240):
            if p.poll() is not None:
                raise RuntimeError('exit ' + str(p.returncode))
            try:
                ids = client.get(url(k) + '/v1/models').json()['data']
                if any(item.get('id') == model for item in ids):
                    return model
            except (httpx.HTTPError, ValueError, KeyError):
                pass
            time.sleep(1)
    raise TimeoutError('未找到所选模型')


def end(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=35)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()
