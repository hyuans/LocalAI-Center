#!/bin/zsh
set -eu
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset PYTHONHOME PYTHONPATH
cd "${0:A:h}"
fail(){ echo "安装停止　$1"; exit 1; }
[[ $(uname -m) == arm64 ]] || fail "请在 Apple 芯片 Mac 原生终端运行。"
base="$HOME/Library/Application Support"
dest="$base/LocalAIStandard"
app="本地 AI 控制中心.app"
model=Qwen4-Unbound-4bit.tar
file="$PWD/$model"
[[ -f "$file" ]] || file="$PWD/../$model"
[[ -f "$file" ]] || fail "请将 $model 放在安装脚本旁或上一级目录。"
[[ ! -e "$dest" && ! -e "$HOME/Applications/$app" ]] || fail "已存在同名安装或应用，未覆盖。"
mkdir -p "$base" "$HOME/Applications"
(( $(df -k "$base" | awk 'END {print $4}') > 39845888 )) || fail "请至少留出 38 GiB 可用空间。"
verify(){ local sum; sum=$(/usr/bin/openssl dgst -sha256 -binary "$1" | od -An -tx1 | tr -d ' \n'); [[ "$sum" == "$2" ]] || fail "文件校验失败 $1"; }
echo "1/4 校验程序和模型，约 30 GiB，请等待…"
verify Standard.tar.gz d4d82583d4696e04de4d70b1ac8bcf2aac9eaa1166185b78d8fe7d7a962ba1b0
verify "$file" 781579f900f879a5c7f01f947b98ce26b44863a628b3d76bbfa2fd9c765e9d85
tmp=$(mktemp -d "$base/.LocalAIStandard.XXXXXXXX")
trap 'if [[ -d "$tmp" ]]; then echo "未完成的临时目录 $tmp"; fi' EXIT
echo "2/4 解包控制中心与运行时…"
tar -xzf Standard.tar.gz -C "$tmp"
cd "$tmp"
codesign --verify --strict "$app"
runtime/bin/python3 -Es -c 'import httpx,fastapi,uvicorn,mlx.core'
work/engines/mometal/build/mometal --help >/dev/null 2>&1
echo "3/4 导入模型，两套引擎共用一份…"
tar -xf "$file" -C work/engines/weights
mv work/engines/weights/model work/engines/weights/Qwen4-35B-A3B-Unbound-MLX-4bit
echo "4/4 安装到当前用户…"
cd "$base"
mv "$tmp" "$dest"
ditto "$dest/$app" "$HOME/Applications/$app"
if [[ ! -e "$HOME/Desktop/$app" && -d "$HOME/Desktop" ]]; then ln -s "$HOME/Applications/$app" "$HOME/Desktop/$app" || true; fi
echo "安装完成。打开 ~/Applications/$app，选择 mometal，点击启动服务。"
