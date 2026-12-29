#!/bin/bash
# 从本地副本或固定版本安装，校验通过后才移动到引擎目录。
set -euo pipefail
umask 077
base="$HOME/Library/Application Support/LocalAIStandard/work/engines"
name=Qwen4-35B-A3B-Dflash2
rev=162f0a55c9d0649a91eaf7d4514df15f6c5c95c8
dest="$base/$name"
[[ -d "$base" ]] || { echo '请先安装控制中心'; exit 1; }
verify() {
  (cd "$1" && shasum -a 256 -c <<'SUMS'
62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f  config.json
50dd263ecee4e8e8ec26c1a7c3d3b9630450305483c35cad2f4b60cb7ad3dc9d  model.safetensors
SUMS
  )
}
if [[ -e "$dest" || -L "$dest" ]]; then
  echo '已存在，仅检查文件，不覆盖'
  verify "$dest"
  exit
fi
tmp=$(mktemp -d "$base/.draft.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
for file in config.json model.safetensors; do
  if [[ -n "${1:-}" ]]; then
    cp "$1/$file" "$tmp/$file"
  else
    curl --fail --location --retry 3 --proto '=https' \
      "https://huggingface.co/RadixArk/$name/resolve/$rev/$file" -o "$tmp/$file"
  fi
done
verify "$tmp"
mv "$tmp" "$dest"
echo '安装完成，请在控制中心选择 MoMetal 并启用 DFlash 2。'
