#!/bin/bash
# One-shot: rebuild manifests from run dirs, then regenerate every analysis
# table.  Run after the B/C expansion batch finishes.
cd "${ICME_ROOT:-$HOME/ICME/exp}" || exit 1
. .venv/bin/activate
echo "######## refresh manifests"
for x in a b c d; do
  python harness/add_status.py $x
  python harness/obs.py $x
  python harness/build_sig.py $x
done
python harness/summary.py
echo
for m in a_variance b_severity c_knn d_ceiling; do
  echo "######## $m"
  python analysis/$m.py > analysis/out/$m.log 2>&1 && echo "  ok -> analysis/out/$m.log" || echo "  FAILED"
done
echo "######## e_clip"
python analysis/e_clip.py > analysis/out/e_clip.log 2>&1 && echo "  ok" || echo "  FAILED (see analysis/out/e_clip.log)"
echo ALL_ANALYSES_DONE
