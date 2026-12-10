# Carriers

The framework does not redistribute third-party RTL. `tools/fetch_carriers.sh`
clones the three designs below; `harness/` contains only our testbenches,
drivers and extraction code.

| Archetype | Design (upstream) | Code used | License status |
|---|---|---|---|
| A pixel-stream | `ps_gaussian` in [georgeyhere/FPGA-Video-Processing](https://github.com/georgeyhere/FPGA-Video-Processing) | `ps_gaussian.v`, `ps_kernel_control.v`, `ps_linebuffer.v` | No license file in the snapshot we used; fetched, not redistributed |
| B block-transform | `jpeg_output.v`, a baseline JPEG decoder built on [ultraembedded/core_jpeg](https://github.com/ultraembedded/core_jpeg) | `jpeg_output.v` + decoder core | Upstream core is Apache-2.0; wrapper has no license file; fetched, not redistributed |
| C entropy / bitstream | `jpeg_dht.v` in the same decoder (built with `SUPPORT_WRITABLE_DHT=1`) | `jpeg_dht.v` | Same as B |
| D display-timing | [nmdbxqmz/FPGA-based-image-processing](https://github.com/nmdbxqmz/FPGA-based-image-processing) | `lcd_driver.v` | MIT |

## Notes

* **A** needs a 7-bit stimulus: the 11-bit accumulator overflows on 8-bit input
  and produces contour artefacts.
* **B/C** share one decoder and one stimulus on purpose. That is what makes the
  controlled comparison valid: a block-transform and an entropy defect reach the
  output through the same path.
* **C** must be mutated in `jpeg_dht.v` with `SUPPORT_WRITABLE_DHT=1`. The static
  Huffman-table module is dead code in that configuration; mutating it has no
  observable effect.
* The upstream repositories move. If a URL in `fetch_carriers.sh` no longer
  resolves, point `CARRIER_*_REPO` at the fork you used and record the commit.
