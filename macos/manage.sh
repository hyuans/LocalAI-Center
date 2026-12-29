#!/bin/bash
set -eu
cd "$(dirname "$0")"
root="$HOME/Library/Application Support/LocalAIStandard"
py="$root/runtime/bin/python3"
[[ -x "$py" ]] || py=$(command -v python3)
files=(work/center/{index.html,icon.svg,server.py} work/monitor.html work/engines/{engine,gateway,numeric,om_loader}.py)
check(){
 "$py" -Es - "${files[@]}" <<'PY'
import sys, pathlib
for f in sys.argv[1:]:
 p=pathlib.Path(f)
 if p.suffix=='.py':compile(p.read_text(),f,'exec')
h=pathlib.Path('work/center/index.html').read_text()
assert all(t in h for t in ['mometal','oMLX','262144','/change'])
print('静态检查通过')
PY
}
case "${1:-test}" in
 test) check; exit;;
 deploy) check; src="$PWD";;
 rollback) src="$root/backups/${2:?请指定备份编号}"; [[ "$2" =~ ^[0-9]+$ ]] || exit 1;;
 *) exit 2;;
esac
[[ -x "$root/runtime/bin/python3" ]] || { echo '请先安装标准版'; exit 1; }
# 旧版控制台还有标准版不管理的启动项，必须保留原有入口。
if [[ "$1" == deploy ]] && grep -Eiq 'MTPLX|MLX-VLM|Ollama[[:space:]]*·' "$root/work/center/index.html"; then
 echo '检测到多引擎控制台。标准版只管理 MoMetal 和 oMLX，已停止部署，未覆盖原文件。'
 exit 1
fi
for port in 8765 8097 8098 8112 8113; do
 if /usr/sbin/lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null; then echo '请先停止引擎，并从菜单栏退出控制中心'; exit 1; fi
done
backup="$root/backups/$(date +%Y%m%d%H%M%S)"
mkdir -p "$root/backups"; mkdir "$backup"
for f in "${files[@]}"; do
 [[ -f "$src/$f" && -f "$root/$f" ]] || exit 1
 mkdir -p "$backup/$(dirname "$f")"; cp "$root/$f" "$backup/$f"
done
echo "回滚命令 ./manage.sh rollback ${backup##*/}"
for f in "${files[@]}"; do cp "$src/$f" "$root/$f"; done
