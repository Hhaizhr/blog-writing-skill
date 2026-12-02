#!/usr/bin/env bash
# 把 SVG 渲染成二倍图 PNG（macOS 用 Chrome）
# 用法: ./svg2png.sh 图.svg 输出.png [宽=1040] [高=760]
set -euo pipefail
src="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; out="$2"; w="${3:-1040}"; h="${4:-760}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [ -x "$CHROME" ]; then
  "$CHROME" --headless=new --disable-gpu --no-sandbox --no-first-run \
    --user-data-dir="$(mktemp -d)" --hide-scrollbars --force-device-scale-factor=2 \
    --screenshot="$out" --window-size="$w,$h" "file://$src"
elif command -v rsvg-convert >/dev/null; then
  rsvg-convert -z 2 -o "$out" "$src"
else
  echo "没找到 Chrome 或 rsvg-convert，装一个再来" >&2; exit 1
fi
