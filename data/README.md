# Data layout

No measurements are shipped in this repository. This file documents what the
pipeline produces so that the analysis modules can be pointed at your own runs.

## Root

Every path is derived from `ICME_ROOT` (default: `~/ICME/exp`):

```
$ICME_ROOT/
  carriers/            upstream RTL, cloned by tools/fetch_carriers.sh
  stimuli/             a7.hex, jpeg_0001.hex
  runs/<id>/           one directory per mutant
  manifest/<arch>_obs.csv
  manifest/<arch>_sig.csv
```

## `runs/<id>/`

| File | Content |
|---|---|
| `meta.json` | `id`, `archetype`, `class`, `target`, mutation record, `sim_status` |
| `sim.vvp`, `sim.log` | compiled model and simulator log |
| `out.txt` | raw pixels, one value per line |
| `frame.pgm` / `frame.ppm` | extracted frame (A uses PGM, B/C/D use PPM) |

`sim_status` is one of `complete`, `partial`, `deadlock`, `build_fail`.
`add_status.py` replays the run directories and rewrites this field, so the
status always reflects what is on disk.

## `manifest/<arch>_obs.csv`

| Column | Meaning |
|---|---|
| `id` | run directory name |
| `cls`, `target` | syntactic class and mutated file |
| `sim_status` | see above |
| `pixels`, `frac_alive` | how much of the frame the simulator emitted |
| `frac_changed`, `max_abs`, `mean_abs` | frame vs. reference, only when a frame exists |
| `observable` | `1` if the run is not a build failure |

**`observable` is not "visible".** A deadlocked run is flagged observable but
emits no frame. The analyses therefore condition on `frac > 0`: at least one
pixel differs from the reference.

## `manifest/<arch>_sig.csv`

One row per mutant that produced a frame of the reference size.

| Column | Meaning |
|---|---|
| `frac`, `bbox`, `spread` | affected area, bounding-box area, spatial spread |
| `worst`, `mean_abs` | 99th percentile and mean of the difference map |
| `blockiness`, `ring` | block-boundary energy ratio, ringing ratio |
| `cdr`, `cdg`, `cdb` | mean absolute difference per colour channel |
| `rowdom`, `coldom` | concentration of the damage on one row / column |
| `psnr`, `ssim`, `ssim_worst`, `edge` | the four quality measures |

Rows whose difference map is empty (equivalent under the stimulus) carry
`psnr = 100` and zero descriptors. They are excluded from every severity or
variance statistic and from the localization set.

## Reproducing the paper's dataset

```bash
export ICME_ROOT=$PWD
bash tools/fetch_carriers.sh
python harness/make_stim7.py && python harness/make_test_jpeg.py && python harness/jpeg_to_mem.py
python harness/campaign.py 6 41
python harness/campaign_d.py 6 41
python harness/campaign_bc.py 12 707
for x in a b c d; do
  python harness/add_status.py $x; python harness/obs.py $x; python harness/build_sig.py $x
done
```

The campaign drivers are deterministic given `(per_class, seed)`: the same pair
reproduces the same mutant set. Run one campaign at a time; the simulators are
CPU-bound and a second campaign will slow both.
