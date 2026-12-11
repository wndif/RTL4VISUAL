#!/usr/bin/env bash
# Run the end-to-end demo: inject -> simulate -> sign -> analyse.
#
#   bash demo/run_demo.sh [--per-schema N] [--seed S]
#
# Needs Icarus Verilog and the Python environment described in README.md.
set -euo pipefail
cd "$(dirname "$0")/.."

export PYTHONPATH="$PWD/harness${PYTHONPATH:+:$PYTHONPATH}"

python -m inject.demo --out demo_out "$@"

echo
echo "=== analysis on the demo manifest"
ICME_ROOT="$PWD/demo_out" python analysis/b_severity.py
