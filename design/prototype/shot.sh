#!/bin/bash
# Screenshot one artboard with reduced motion on, through the local preview.
# Needs the preview server: python3 -m http.server 8765 --directory design
# usage: shot.sh File.dc.html [height] [query, e.g. 'state=%7B%22tab%22%3A1%7D'] [suffix]
F=$1; H=${2:-1000}; P=${3:-}; S=${4:-}
OUT=${SHOTS:-$(cd "$(dirname "$0")/.." && pwd)/screenshots}
mkdir -p "$OUT"
URL="http://localhost:8765/prototype/preview/h.html?file=../../canvas/$F"
[ -n "$P" ] && URL="$URL&$P"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars --force-prefers-reduced-motion --window-size=1440,$H --virtual-time-budget=4000 --screenshot="$OUT/${F%.dc.html}$S.png" "$URL" >/dev/null 2>&1
echo "$OUT/${F%.dc.html}$S.png"
