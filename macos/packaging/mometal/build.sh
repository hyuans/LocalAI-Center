#!/bin/bash
# 在临时目录编译，不更换正在使用的标准版二进制。
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
dest="$HOME/Library/Application Support/LocalAIStandard/work/engines/mometal-abliterated"
[[ $(uname -m) == arm64 && $(uname -s) == Darwin ]] || exit 1
[[ -d "${dest%/*}" && ! -e "$dest" ]] || { echo '请检查控制中心安装目录，已有版本不会被覆盖'; exit 1; }
tmp=$(mktemp -d "${dest%/*}/.build.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
rev=0cc6b915dcf60d4f773a6fd572b198bf07203db5
git init -q "$tmp/src"
git -C "$tmp/src" fetch --depth 1 https://github.com/tinjakr/mometal.git "$rev"
git -C "$tmp/src" checkout --detach "$rev"
git -C "$tmp/src" apply "$dir/qwen4.patch"
cmake -S "$tmp/src" -B "$tmp/build" -DCMAKE_BUILD_TYPE=Release -DMOMETAL_ENABLE_LTO=OFF
cmake --build "$tmp/build" --target mometal test_qwen4_moe -j 6
export MOMETAL_SHADER_OVERRIDE_DIR="$tmp/src/shaders"
"$tmp/build/test_qwen4_moe" --synthetic
mkdir -p "$tmp/out/build"
cp "$tmp/build/mometal" "$tmp/out/build/"
cp -R "$tmp/src/shaders" "$tmp/out/"
cp "$tmp/src/LICENSE" "$tmp/out/"
"$tmp/out/build/mometal" --version
mv "$tmp/out" "$dest"
