# BC_jpeg / core_jpeg simulation harness — notes

Carrier: `carriers/BC_jpeg/` (github `fumimaker/jpeg_decoder`, which vendors
`ultraembedded/core_jpeg` with a few local changes).

## 1. RTL / top level

The decoder RTL is the 23 files in

```
carriers/BC_jpeg/jpeg_decoder/jpeg_decoder.srcs/sources_1/imports/src_v/*.v
```

A pristine copy (taken once, never modified) lives in `harness/rtl/bc_jpeg/`;
the harness compiles that copy so the carrier tree stays untouched.

**Top module: `jpeg_core`** (`jpeg_core.v`). Ports used by the testbench:

| port | dir | width | meaning |
|---|---|---|---|
| `clk_i`, `rst_i` | in | 1 | clock, **active-high** sync reset |
| `inport_valid_i` | in | 1 | input word valid |
| `inport_data_i` | in | 32 | 4 JPEG bytes, little-endian packed |
| `inport_strb_i` | in | 4 | byte enables (use `4'hf`) |
| `inport_last_i` | in | 1 | last word (optional) |
| `inport_accept_o` | out | 1 | **pulses only on byte 3 of a word** |
| `outport_valid_o` | out | 1 | pixel valid |
| `outport_accept_i` | in | 1 | pixel accept (tie high) |
| `outport_width_o`, `outport_height_o` | out | 16 | from SOF |
| `outport_pixel_x_o`, `_y_o` | out | 16 | pixel coordinate |
| `outport_pixel_r_o`, `_g_o`, `_b_o` | out | 8 | **RGB888** |
| `idle_o` | out | 1 | high before start / after BLOCK_EOF |

Hierarchy:

* `jpeg_core` instantiates **`jpeg_output`** as `u_jpeg_output` (plus
  `jpeg_input`, `jpeg_dht`, `jpeg_idct`, `jpeg_dqt`, `jpeg_bitbuffer`,
  `jpeg_mcu_proc`).
* `jpeg_dht` instantiates **`jpeg_dht_std_cx_dc`** as `u_dht_cx_dc` (and the
  `_y_dc`, `_y_ac`, `_cx_ac` standard-table ROMs).

## 2. How the decoder is fed

* 32-bit AXI-stream-like input, **4 JPEG bytes per word**, byte 0 in bits
  `[7:0]`, byte 1 in `[15:8]`, byte 2 in `[23:16]`, byte 3 in `[31:24]`
  (`jpeg_input.v` byte mux). One line of `stim.hex` is
  `b0 | b1<<8 | b2<<16 | b3<<24`, printed `%08x`.
* `jpeg_input` consumes **one byte per clock**. Because
  `inport_accept_o = last_byte_w && inport_accept_w` (`last_byte_w` true on
  byte 3), each 32-bit word must be held for 4 clocks.
* **Critical gotcha:** `inport_valid_i` must stay high *continuously* across
  word boundaries. If valid drops for even one cycle, the LENH/LENL marker
  length state machine is re-evaluated with the next byte and the segment
  length is corrupted (observed as a deadlock in `STATE_DQT_DATA` with
  `length_q == 16'hFFFE`). The original `sim_top.v` also holds valid high.
* `$readmemh` loads the stimulus; the testbench feeds words until an
  uninitialised (`x`) word is found.

## 3. How pixels come out

* RGB888, one pixel per `outport_valid_o` cycle, `outport_accept_i` tied high.
* Output order is **8x8 block order**, not full raster:
  `pixel_x = block_x*8 + idx%8`, `pixel_y = block_y*8 + idx/8`, where the
  block id comes from `jpeg_mcu_id`. For 4:4:4 the block grid is the MCU grid
  so a block is raster-like only inside 8x8 tiles; for 4:2:0 the four Y blocks
  of an MCU are emitted in the order (0,0),(8,0),(0,8),(8,8). `tb_jpeg.v`
  therefore re-orders into a full raster in a frame buffer before dumping.
* The decoder emits **whole 8x8 blocks**, so for image heights not a multiple
  of 8 (or 16 for 4:2:0) it outputs a few padded rows/columns past
  `outport_height_o`; the testbench drops anything outside `height x width`.
* `outport_width_o`/`outport_height_o` are the SOF dimensions (1280x720 here).

## 4. `0001.mem` / stimulus

`carriers/BC_jpeg/0001.mem` is **byte-for-byte identical to `0001.jpg`**
(md5 `f5b9e7c33618d8fb046f1fd8323f4c19`), i.e. raw JPEG, *not* a `$readmemh`
hex file. It cannot be used directly.

`harness/jpeg_to_mem.py` converts the JPEG to the word format above. Its
output for `0001.jpg` is exactly the repo's own converted file
`jpeg_decoder/out_readmemh.txt` (md5
`3d4b5d16ae996cf9e61dc0df672ca9c6`, 52264 words). The harness uses
`stimuli/jpeg_0001.hex`, produced with:

```
.venv/bin/python harness/jpeg_to_mem.py carriers/BC_jpeg/0001.jpg \
    stimuli/jpeg_0001.hex
```

`stimuli/` also has two small 160x90 test images (4:4:4 and 4:2:0) used for
fast bring-up.

## 5. Resolution and verification

* `0001.jpg`: **1280 x 720**, 3 components, all sampling factors H=V=1
  (**4:4:4**, baseline, no restart markers). Determined by parsing the SOF0
  marker (`harness/jpeg_inspect.py`) and confirmed by the RTL's
  `outport_width_o/outport_height_o` (printed as `OUT_WIDTH`/`OUT_HEIGHT`).
* Gold run vs. Pillow's decode of `0001.jpg`: **PSNR 42.10 dB, MAE 1.70**
  (decoded mean 179.27 vs. reference 180.26), i.e. clearly the same picture
  (the RTL IDCT is fixed-point, so it is not bit-exact). A side-by-side
  preview is `runs/bc_gold/compare.png`.
* Small 160x90 4:4:4 and 4:2:0 sanity images both decode at ~41 dB PSNR.

## 6. Files in the harness

| file | purpose |
|---|---|
| `tb_jpeg.v` | drives `jpeg_core` from `stim.hex`, dumps `out.txt` (`%06x`/line, row-major) |
| `run_jpeg.sh` | `iverilog` compile + `vvp` run into an output directory |
| `jpeg_frame.py` | `out.txt` -> PPM (P6) `width height` |
| `jpeg_to_mem.py` | JPEG -> `$readmemh` 32-bit word file |
| `jpeg_inspect.py`, `jpeg_markers.py` | SOF / marker inspection helpers |
| `make_test_jpeg.py`, `compare_ppm.py` | test-image generation, PSNR check |
| `rtl/bc_jpeg/` | copy of the 23 carrier RTL files |

## 7. Commands

Gold run:

```
cd /home/wj/ICME/exp
harness/run_jpeg.sh runs/bc_gold stimuli/jpeg_0001.hex
.venv/bin/python harness/jpeg_frame.py runs/bc_gold/out.txt \
    runs/bc_gold/frame.ppm 1280 720
```

`run_jpeg.sh` compiles into the output dir (`sim.vvp`), copies the stimulus to
`stim.hex`, runs `vvp` and leaves `sim.log`, `build.log`, `out.txt`.

Verification of the gold run:

```
.venv/bin/python harness/compare_ppm.py runs/bc_gold/frame.ppm \
    carriers/BC_jpeg/0001.jpg          # -> PSNR 42.10 dB, MAE 1.70
.venv/bin/python harness/preview_pair.py runs/bc_gold/frame.ppm \
    carriers/BC_jpeg/0001.jpg runs/bc_gold/frame.png runs/bc_gold/compare.png
```

`stimuli/jpeg_0001.hex` is the default stimulus (52264 words, generated from
`0001.jpg`). Small bring-up stimuli: `stimuli/test_160x90_444.hex` and
`stimuli/test_160x90_420.hex`.

Useful plusargs: `vvp sim.vvp +MAXCYC=20000000` overrides the decode watchdog
(default 20M cycles); `TIMEOUT 1` in `sim.log` means the watchdog fired.

For mutation campaigns: `RTL_DIR=/path/to/mutant/rtl harness/run_jpeg.sh
<outdir> <stim.hex>` compiles that directory instead of
`harness/rtl/bc_jpeg` (the directory must contain all 23 decoder `.v` files).

Timing on the VM: the measured gold run took **133 s wall** (compile + run)
for the full 1280x720 frame with `iverilog`, with other jobs competing for
CPU; a 160x90 frame takes ~4 s. The 1280x720 decode is ~8.5M cycles; `out.txt`
is ~6.4 MB (921600 lines).

## 8. Other gotchas

* Reset is **active high** and synchronous; the tb holds it for 64 clocks.
* `jpeg_core`'s default `SUPPORT_WRITABLE_DHT=1` (dynamic Huffman) — the
  carrier changed the upstream default of 0. Keep it.
* The carrier modified `jpeg_input.v`'s length assembly vs. upstream:
  `length_q <= {length_q[15:8], data_r} - 2` (correct big-endian length).
  Do not "fix" this back to upstream.
* `idle_o` goes low on `img_start` (SOI) and high again on `BLOCK_EOF`
  (generated by `jpeg_mcu_proc` after the expected MCU count), not on EOI.
* The testbench does not rely on `inport_last_i`; the EOI marker is enough and
  avoids dropping the final `0xd9` when the file length is not a multiple of 4.
* `out.txt` values are RGB packed as `{r,g,b}`; `%06x` so `d9dedf` = RGB
  (0xd9, 0xde, 0xdf).
