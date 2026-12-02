#!/usr/bin/env bash
# 把 mermaid 源码渲染成二倍图 PNG
# 用法: ./mermaid2png.sh 图.mmd 输出.png [宽度=1600]
set -euo pipefail
src="$1"; out="$2"; width="${3:-1600}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
args=(-i "$src" -o "$out" -b white -w "$width" -s 2)
if [ -x "$CHROME" ]; then
  printf '{"args":["--no-sandbox","--disable-setuid-sandbox"],"executablePath":"%s"}' "$CHROME" > /tmp/mmdc-puppeteer.json
  args+=(-p /tmp/mmdc-puppeteer.json)
fi
export npm_config_cache="${npm_config_cache:-/tmp/npm-cache}"
export PUPPETEER_SKIP_DOWNLOAD=1
npx -y @mermaid-js/mermaid-cli@11 "${args[@]}"
