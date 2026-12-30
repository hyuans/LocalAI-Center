from pathlib import Path
import subprocess
import time
import urllib.request
import webbrowser

home = Path(__file__).resolve().parent
url = 'http://127.0.0.1:8765'
def ready():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + '/api/status', timeout=2) as response:
            return response.status == 200
    except Exception:
        return False
if not ready():
    with (home / 'panel.log').open('ab') as log:
        subprocess.Popen([str(home.parent / 'Strata/.venv/Scripts/pythonw.exe'), str(home / 'panel.py')], cwd=home, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)
    for _ in range(40):
        if ready():
            break
        time.sleep(.5)
if ready():
    webbrowser.open(url)
else:
    import ctypes
    ctypes.windll.user32.MessageBoxW(0, '控制面板启动失败，请查看 panel.log', '本地 AI 控制中心', 16)
