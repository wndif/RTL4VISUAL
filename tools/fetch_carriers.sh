#!/usr/bin/env bash
# Clone the three carrier designs into $ICME_ROOT/carriers.
#
# The framework does not redistribute third-party RTL. If an upstream URL has
# moved, override the matching variable and record the commit you used.
set -euo pipefail

ROOT="${ICME_ROOT:-$HOME/ICME/exp}"
DEST="$ROOT/carriers"
mkdir -p "$DEST"

A_REPO="${CARRIER_A_REPO:-https://github.com/georgeyhere/FPGA-Video-Processing}"
BC_REPO="${CARRIER_BC_REPO:-https://github.com/fumimaker/jpeg_output}"
D_REPO="${CARRIER_D_REPO:-https://github.com/nmdbxqmz/FPGA-based-image-processing}"

clone() {  # name url
  local name="$1" url="$2"
  if [ -d "$DEST/$name/.git" ]; then
    echo "[skip] $name already cloned"
    return
  fi
  echo "[clone] $name <- $url"
  git clone --depth 1 "$url" "$DEST/$name" || {
    echo "[warn] could not clone $name from $url" >&2
    return 1
  }
}

clone A_gaussian "$A_REPO" || true
clone BC_jpeg    "$BC_REPO" || true
clone D_lcd      "$D_REPO" || true

echo
echo "Expected anchors:"
echo "  A : ps_gaussian.v, ps_kernel_control.v, ps_linebuffer.v"
echo "  BC: jpeg_output.v, jpeg_dht.v  (needs ultraembedded/core_jpeg)"
echo "  D : lcd_driver.v"
echo
echo "Record the commit of each clone in your run log; the code in harness/ was"
echo "written against the snapshots listed in docs/CARRIERS.md."
