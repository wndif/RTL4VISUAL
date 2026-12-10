#!/bin/bash
# usage: run_ps.sh <rtl_dir> <outdir> <stim.hex>
set -e
RTL=$(cd "$1" && pwd)
OUT=$(mkdir -p "$2" && cd "$2" && pwd)
STIM=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$OUT"
iverilog -g2005-sv -o sim.vvp \
  "$RTL/ps_kernel_control.v" \
  "$RTL/ps_gaussian.v" \
  "$RTL/ps_linebuffer.v" \
  "$HERE/tb_ps.v" 2> build.log
cp "$STIM" stim.hex
vvp sim.vvp > sim.log 2>&1
grep OUTPUT_PIXELS sim.log || true
