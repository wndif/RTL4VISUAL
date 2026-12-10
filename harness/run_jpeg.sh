#!/bin/bash
# usage: run_jpeg.sh <outdir> [stim.hex]
#
# Compiles the BC_jpeg decoder + tb_jpeg.v with iverilog and runs one frame.
# Writes <outdir>/out.txt (one %06x RGB value per line, row-major) and logs.
# The default stimulus is the full 1280x720 0001.jpg conversion.
set -e

if [ $# -lt 1 ]; then
  echo "usage: $0 <outdir> [stim.hex]" >&2
  exit 2
fi

HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
if [ $# -ge 2 ]; then
  STIM=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
else
  STIM=${ICME_ROOT:-$HOME/ICME/exp}/stimuli/jpeg_0001.hex
fi
RTL=${RTL_DIR:-$HERE/rtl/bc_jpeg}

if [ ! -f "$STIM" ]; then
  echo "run_jpeg: missing stimulus $STIM" >&2
  exit 2
fi

cd "$OUT"
cp "$STIM" stim.hex

iverilog -g2005-sv -o sim.vvp \
  "$RTL"/*.v \
  "$HERE/tb_jpeg.v" 2> build.log

vvp sim.vvp > sim.log 2>&1

grep -E 'STIM_WORDS|OUT_WIDTH|OUT_HEIGHT|OUT_PIXELS|SIM_CYCLES|TIMEOUT|ERROR' sim.log || true
echo "run_jpeg: out.txt -> $OUT/out.txt"
