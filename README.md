# RTL4VISUAL

**What does a hardware bug look like?**

A framework for injecting RTL design defects into multimedia pipelines, measuring
what they do to the picture, and bounding what a picture can tell you about the
defect that produced it.

This is the code behind *"What Does a Hardware Bug Look Like? Visual Impact of
Design Defects in Multimedia Pipelines"*. The repository is **data-free by
design**: it ships the method and the analysis, not the measurements. Every run
directory, manifest and table can be regenerated from the code here.

---

## Why two axes

A design defect is not a random bit flip. It is a mistake written into the
source, and the picture it produces depends on two things at once: **what the
edit is** and **where in the dataflow it lands**. We make that explicit by
representing a defect as a coordinate

```
δ  →  (κ, α, x)
        κ : syntactic class, 9 repair-derived families
        α : dataflow archetype — A pixel-stream, B block-transform,
                                  C entropy/bitstream, D display-timing
        x : stimulus
```

Holding the design and the stimulus fixed turns one vague question ("how bad is
it?") into two separable ones: how the artifact differs **between archetypes**
and **between classes**. The four tests below answer what each axis explains,
how severe the damage is, whether quality metrics agree, and how much of the
coordinate an image can give back.

## What is in the box

```
harness/          produce the measurements: mutation, simulation, frame
                  extraction, the 12-D impact signature and four metrics
harness/inject/   AST-level injection: the nine classes of the paper,
                  31 operators (19 from Mantra2, 12 ours)
harness/miner/    repair mining: 42 queries, repository screening,
                  fix-commit mining, rule-based labelling
analysis/         the four tests — this is the part worth reading
demo/             a 32×32 design and testbench that run the whole pipeline
tools/            carrier fetcher, synthetic-manifest generator
data/             manifest schema and regeneration recipe
docs/             upstream attribution
```

`analysis/` depends on **NumPy only**. No SciPy, no scikit-learn: every
statistic below is implemented in `analysis/common.py` in a few dozen lines, so
the numbers in the paper can be audited rather than trusted.

---

## How defects are injected

The paper's taxonomy has nine classes. Eight of them are reachable from
[Mantra2](https://github.com/wndif/Mantra), whose 19 operators cover assignment,
expression, bit-vector/access, timing and port edits. Mantra2 also ships the
**patched PyVerilog front end** the paper refers to: stock PyVerilog 1.2.1 does
not carry the node ids the operators rely on, so four compatibility files are
copied over the installed package before parsing.

The remaining classes — **structure, declaration, instantiation, condition**,
plus the literal-width case — are implemented here in
`harness/inject/operators.py` and registered in Mantra2's pattern catalogue via
`harness/inject/patterns_extra.yaml`. Mantra2 imports an operator class from a
`module:` field when one is declared, so the extensions go through the same
engine, the same node selection and the same code generator as the upstream
operators.

| Class | Origin | Operator family (paper, Table 1) | Schemas |
|---|---|---|---|
| assignment | Mantra2 | delete/insert assignment, `<=`/`=` flip, target swap | 6 |
| structure | ours | delete/duplicate case branch, shift case label | 3 |
| expression | Mantra2 | operator/operand/constant replace, term delete | 3 |
| declaration | ours | add/drop `signed`, narrow declared range | 2 |
| instantiation | ours | drop/swap/constify a port connection | 3 |
| condition | ours | negate, shift bound by one, drop a conjunct | 3 |
| width | mixed | range ±1, part-select offset, literal width | 7 |
| port | Mantra2 | flip direction, narrow an output port | 2 |
| timing | Mantra2 | edge flip, add opposite edge, drop sensitivity entry | 3 |

`harness/inject/taxonomy.py` is the single source of truth for this table; the
paper's wording for each family is stored next to the schema list, so code and
manuscript cannot drift apart.

---

## The four tests

### 1 · Variance decomposition — `analysis/a_variance.py`

*Which axis explains which part of the artifact?*

For each of the twelve descriptors we compute a one-way effect size

```
η²(factor) = SS_between / SS_total
```

and report it for `class` and for `archetype`. Two corrections matter:

* **ω²** removes the upward bias of η² for small groups;
* **partial η²** comes from the two-way model. Class has nine levels and
  archetype four, so marginal η² mechanically favours the richer factor; partial
  η² isolates what each factor adds given the other.

Significance comes from **10{,}000 label permutations** per descriptor
(Bonferroni over 12 × 2 tests). The scripts print the full table: descriptor,
η²(class), η²(archetype), ω², partial η², permutation p, dominant axis.

### 2 · Severity and metric agreement — `analysis/b_severity.py`

*How hard does it hit, and do the quality metrics tell the same story?*

* PSNR quantiles per archetype and per class, plus the mass below 15 dB.
* A **two-component 1-D Gaussian mixture** (EM, multi-restart, BIC against a
  single Gaussian) to ask whether the severity distribution is really bimodal,
  and a bimodality coefficient as a second opinion.
* **Cohen's κ** between every pair of the four metrics on a common three-tier
  severity scale (severe / moderate / mild), with bootstrap CIs, plus linear
  **weighted κ** for the ordinal tiers and **Spearman ρ** as a threshold-free
  cross-check.

The point is not to rank metrics but to show where they dissociate: global
metrics are area-weighted, the worst-block metric is not.

### 3 · Localization — `analysis/c_knn.py`

*How much of the coordinate can a predictor recover?*

A deliberately plain protocol: **k = 5, Euclidean distance, z-scored features,
statistics taken from the training fold only**. Three regimes:

* **leave-one-out** over all artifacts (top-1, top-3, macro-F1);
* **within one design** (the controlled B/C setting);
* **leave-one-design-out** — train on three designs, test on the fourth.

Identical signatures are removed before scoring. Two mutants that produce the
same twelve numbers are indistinguishable to any predictor, and scoring one
against the other is leakage, not skill.

### 4 · Identifiability bound — `analysis/d_ceiling.py`

*What could **any** predictor recover?*

Algorithm 1 of the paper. At resolution ε the signatures are partitioned by
**single linkage**, each cell is assigned its majority class, and the weighted
majority accuracy is

```
C(ε) = Σ_c  p(c) · max_k p(k | c)
```

which is the best a predictor can do if its decisions depend on the signature
only at that resolution. `d_ceiling.py` sweeps ε and reports the partition size,
coverage, and the bound.

The in-sample value is optimistic — the partition is built from the points it
then scores. The script therefore also computes a **leave-one-out** variant: for
every point the partition is rebuilt without it, and the point is scored against
the union of the cells its ε-neighbours fall into. The gap between the two is the
optimism of the published bound.

### Supporting experiments

| Module | What it adds |
|---|---|
| `g_bc_contrast.py` | the controlled B-vs-C contrast: Mann–Whitney U with tie-corrected normal approximation and rank-biserial effect size, for descriptors and for quality metrics. Same decoder, same stimulus, different module class — the cleanest test in the paper. |
| `f_observability.py` | per-(class, archetype) visibility: how many mutants of a cell produce a frame at all, how many of those differ from the reference. This is where "defects that kill the decoder" are separated from "defects that corrupt the picture". |
| `e_clip.py` | the same k-NN protocol on **frozen CLIP ViT-B/32** features of the defective frame. If a generic encoder also fails to recover the class, the limit is in the image, not in our descriptors. |

---

## Requirements

* **Python 3.11 or 3.12** (the demo and the paper's run were produced on 3.12).
  PyVerilog 1.2.1 does not install cleanly on newer interpreters.
* **Icarus Verilog 12.0** — `iverilog` and `vvp` on `PATH`; PyVerilog also shells
  out to it as a preprocessor.
* `pip install -r requirements.txt` (NumPy, Pillow, PyYAML, PyVerilog, Mantra2).

Mantra2 is installed from source so the bundled PyVerilog compatibility files
are available:

```bash
pip install "mantra2 @ git+https://github.com/wndif/Mantra"
```

## Quick start: the demo

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
bash demo/run_demo.sh
```

The demo is a 32×32 design (`demo/rtl/`) with a testbench that writes a PGM per
mutant (`demo/tb/`). It runs the whole framework: AST injection over all nine
classes, Icarus Verilog simulation, frame extraction, the 12-D signature, an
observability manifest, and one analysis module on top. On a laptop it finishes
in under a minute; it prints which classes and which schemas actually fired.

```bash
# same pipeline, different budget
bash demo/run_demo.sh --per-schema 3 --seed 11
```

A pure-data smoke test is also available when no simulator is at hand:

```bash
python tools/make_demo_manifest.py --out manifest_demo --runs runs_demo
ICME_ROOT=. python analysis/a_variance.py
```

`make_demo_manifest.py` writes a synthetic `manifest/` with the real schema
(including equivalent mutants and deadlocks) so every analysis module can be
exercised. Its numbers are meaningless; the code paths are not.

Every path is derived from `ICME_ROOT` (default `~/ICME/exp`), so the tree can
live anywhere:

```
$ICME_ROOT/
  carriers/   upstream RTL (fetched, never redistributed)
  stimuli/    a7.hex, jpeg_0001.hex
  runs/<id>/  one directory per mutant: meta.json, sim.log, out.txt, frame.*
  manifest/   <arch>_obs.csv, <arch>_sig.csv
```

## From repositories to a corpus

`harness/miner/` implements the funnel of §5.1: the 42 queries, the repository
screening, the fix-commit mining, and the rule-based labelling of every changed
hunk on the two axes.

```bash
python -m miner.mine --local ~/repos --out corpus   # already-cloned repos
python -m miner.mine --github --out corpus --limit 50   # search + clone
```

| File | Role |
|---|---|
| `queries.py` | 12 domain terms × 3 languages + 6 topic queries, `stars:>=2` |
| `mine.py` | GitHub search or a local clone root → hunk-level `edits.csv` |
| `label.py` | action (insert/update/delete), construct (nine classes), module |

`edits.csv` is the corpus: one row per changed hunk, with the action, the
construct class, the module it falls in, and the added/removed text. The
`--label-only` mode re-labels an existing export without touching the network,
which is also how the labelling rules are unit-tested.

## Regenerating the measurements

```bash
export ICME_ROOT=$PWD
bash tools/fetch_carriers.sh
python harness/make_stim7.py
python harness/make_test_jpeg.py && python harness/jpeg_to_mem.py

# AST injection + simulation, one archetype at a time
python -m inject.campaign --arch A  --per-class 6  --seed 41
python -m inject.campaign --arch D  --per-class 6  --seed 41
python -m inject.campaign --arch BC --per-class 12 --seed 707

for x in a b c d; do
  python harness/add_status.py $x
  python harness/obs.py $x
  python harness/build_sig.py $x
done
```

`inject.campaign` drives the same AST injector as the demo: it mutates one
target file, drops the mutant into a copy of the carrier, compiles and simulates
it with the carrier's testbench, applies the per-archetype wall-clock cap, and
extracts the frame. Campaigns are deterministic in `(per-class, seed)`: the same
pair reproduces the same mutant set. Run one campaign at a time — the simulators
are CPU-bound and a second campaign halves the throughput of both.

---

## Design notes (the things that bite)

**Observability is not "the run finished."** A deadlocked or truncated mutant
emits no frame; it is not a visible artifact. `obs.py` records both, and every
analysis conditions on `frac > 0` — at least one pixel differs.

**Equivalent mutants exist.** A signature whose difference map is empty carries
`psnr = 100` and zero descriptors. It is dropped before any variance, severity or
localization statistic.

**Duplicate signatures leak.** When two mutants produce the same twelve numbers,
a held-out point can be scored against its identical twin. `c_knn.py` and
`d_ceiling.py` deduplicate first and report the reduced set size.

**The bound has two versions.** In-sample is optimistic by construction; the
paper reports the leave-one-out value alongside it and reads the measured
accuracy against that, not against the in-sample one.

**Worst-block SSIM dissents on purpose.** One destroyed 8×8 block moves PSNR very
little and the worst-block metric a lot. That is a real dissociation between
local and global damage, not a bug, and it is reported separately instead of
being folded into a single severity score.

**A timed-out simulation is killed by process group.** `subprocess.run(timeout=)`
kills only the shell wrapper and leaves the simulator spinning, which silently
steals cores from every later mutant.

---

## Results produced by the analysis

Each module writes a TSV to `$ICME_ROOT/analysis/out/` and prints the same table:

| Module | Output |
|---|---|
| `a_variance.py` | `a_variance_observable.tsv`, `a_variance_bc.tsv`, `a_variance_allrows.tsv` |
| `b_severity.py` | `b_psnr_quantiles.tsv`, `b_kappa.tsv`, `b_severity_by_class.tsv`, `b_severity_by_arch.tsv` |
| `c_knn.py` | `c_knn_loo.tsv`, `c_knn_lodo.tsv`, `c_knn_recall.tsv` |
| `d_ceiling.py` | `d_ceiling_class.tsv`, `d_ceiling_archetype.tsv` |
| `e_clip.py` | `e_clip_knn.tsv`, `e_clip_lodo.tsv`, `e_clip_ceiling.tsv` |
| `f_observability.py` | `f_status.tsv`, `f_class_observability.tsv` |
| `g_bc_contrast.py` | `g_bc_contrast.tsv` |

`gen_figs2.py` regenerates the artifact grid and the severity/κ figure from the
same manifest.

## Attribution

The three carriers are third-party open-source designs. They are **fetched, not
redistributed**; see `docs/CARRIERS.md` for authors, links and license status.
The mutation operators extend the MANTRA operator library.

## License

MIT for our code (see `LICENSE`). Third-party RTL keeps its own license.

---

*Prepared for double-blind review. Please do not attempt to identify the
authors.*
