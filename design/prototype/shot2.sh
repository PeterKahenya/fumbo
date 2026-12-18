#!/bin/bash
# Screenshot one artboard with motion on, after budget_ms of play.
# usage: shot2.sh File.dc.html [height] [budget_ms] [suffix]
F=$1; H=${2:-1000}; B=${3:-8000}; S=${4:-_m}
OUT=${SHOTS:-$(cd "$(dirname "$0")/.." && pwd)/screenshots}
mkdir -p "$OUT"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars --window-size=1440,$H --virtual-time-budget=$B --screenshot="$OUT/${F%.dc.html}$S.png" "http://localhost:8765/prototype/preview/h.html?file=../../canvas/$F" >/dev/null 2>&1
echo "$OUT/${F%.dc.html}$S.png"
