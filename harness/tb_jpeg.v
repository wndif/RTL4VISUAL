`timescale 1ns/1ps
//-----------------------------------------------------------------
// Testbench: BC_jpeg / core_jpeg baseline JPEG decoder
//
//  - reads "stim.hex": one 32-bit little-endian-packed JPEG word per line
//    (byte0 -> [7:0], byte1 -> [15:8], ...), as produced by jpeg_to_mem.py
//  - streams the whole JPEG into jpeg_core's input port
//  - captures the RGB888 output stream, re-orders it into a raster, and
//    writes "out.txt": one "%06x" RGB value per line, row-major
//
//  IMPORTANT: jpeg_input.v pulses inport_accept_o only on the last byte of
//  each 32-bit word, and its marker-length registers are re-evaluated on
//  every cycle it is stalled.  inport_valid_i must therefore be held high
//  *continuously* across word boundaries: a single idle cycle between words
//  corrupts the DQT/DHT/SOF length and the decoder deadlocks in DQT_DATA.
//-----------------------------------------------------------------
module tb_jpeg;

  parameter MAX_W    = 1920;
  parameter MAX_H    = 1088;
  parameter CLK_HALF = 5;          // 10 ns period -> 100 MHz
  parameter MAX_CYC  = 20000000;   // decode watchdog (sim cycles)

  reg clk = 1'b0;
  reg rst = 1'b1;

  reg        in_valid = 1'b0;
  reg [31:0] in_data  = 32'b0;
  reg [3:0]  in_strb  = 4'b0;
  reg        in_last  = 1'b0;
  reg        out_accept = 1'b1;    // no backpressure

  wire        in_accept;
  wire        out_valid;
  wire [15:0] out_w, out_h, out_x, out_y;
  wire [7:0]  out_r, out_g, out_b;
  wire        idle;

  reg [31:0] mem [0:1048575];
  reg [23:0] fb  [0:MAX_W*MAX_H-1];

  integer fd;
  integer i;
  integer j;
  integer npix;
  integer nwords;
  integer guard;
  integer maxcyc;
  reg [15:0] W_l, H_l;
  reg        seen_busy;
  reg        got_first;
  reg        done;

  jpeg_core dut (
      .clk_i(clk),
      .rst_i(rst),
      .inport_valid_i(in_valid),
      .inport_data_i(in_data),
      .inport_strb_i(in_strb),
      .inport_last_i(in_last),
      .outport_accept_i(out_accept),
      .inport_accept_o(in_accept),
      .outport_valid_o(out_valid),
      .outport_width_o(out_w),
      .outport_height_o(out_h),
      .outport_pixel_x_o(out_x),
      .outport_pixel_y_o(out_y),
      .outport_pixel_r_o(out_r),
      .outport_pixel_g_o(out_g),
      .outport_pixel_b_o(out_b),
      .idle_o(idle)
  );

  always #CLK_HALF clk = ~clk;

  //-----------------------------------------------------------------
  // Pixel capture: re-order the block-scan output into a raster.
  //-----------------------------------------------------------------
  always @(posedge clk) begin
    if (out_valid === 1'b1) begin
      if (!got_first) begin
        W_l       <= out_w;
        H_l       <= out_h;
        got_first <= 1'b1;
      end
      if (out_x < MAX_W && out_y < MAX_H) begin
        fb[out_y*MAX_W + out_x] <= {out_r, out_g, out_b};
        npix <= npix + 1;
      end
    end
    if (idle === 1'b0)
      seen_busy <= 1'b1;
  end

  //-----------------------------------------------------------------
  // Frame store / stimulus
  //-----------------------------------------------------------------
  initial begin
    npix      = 0;
    nwords    = 0;
    seen_busy = 1'b0;
    got_first = 1'b0;
    W_l       = 16'd0;
    H_l       = 16'd0;
    maxcyc    = MAX_CYC;
    if ($value$plusargs("MAXCYC=%d", maxcyc))
      $display("MAXCYC override %0d", maxcyc);

    for (i = 0; i < MAX_W*MAX_H; i = i + 1)
      fb[i] = 24'hxxxxxx;

    $readmemh("stim.hex", mem);

    // number of words in the stimulus
    i = 0;
    while (i < 600000 && mem[i] !== 32'hxxxxxxxx)
      i = i + 1;
    nwords = i;
    $display("STIM_WORDS %0d", nwords);

    fd = $fopen("out.txt", "w");
    if (fd == 0) begin
      $display("ERROR: cannot open out.txt");
      $finish;
    end

    // reset
    rst      = 1'b1;
    in_valid = 1'b0;
    repeat (64) @(negedge clk);
    rst = 1'b0;
    repeat (16) @(negedge clk);

    //-------------------------------------------------------------
    // Stream the JPEG in.  inport_accept_o pulses on the last byte
    // of each 32-bit word, so hold each word until that pulse.
    // valid MUST stay high across word boundaries (see header).
    //-------------------------------------------------------------
    if (nwords > 0) begin
      @(negedge clk);
      in_valid = 1'b1;
      in_strb  = 4'hf;
      in_data  = mem[0];
      in_last  = 1'b0;

      i = 0;
      done = 1'b0;
      while (!done) begin
        // wait for the accept pulse (combinational, stable during
        // the cycle; sample on the negedge)
        while (in_accept !== 1'b1)
          @(negedge clk);
        @(posedge clk);              // last byte of this word consumed
        i = i + 1;
        if ((i % 10000) == 0) begin
          $display("FED %0d", i);
          $fflush();
        end
        if (i >= nwords) begin
          done = 1'b1;
        end
        else begin
          @(negedge clk);
          in_data = mem[i];
          in_last = 1'b0;
          // valid stays 1
        end
      end
      @(negedge clk);
      in_valid = 1'b0;
      in_strb  = 4'b0;
      in_last  = 1'b0;
    end

    $display("INPUT_DONE");
    $fflush();

    //-------------------------------------------------------------
    // Drain until the decoder reports idle (BLOCK_EOF) or timeout.
    //-------------------------------------------------------------
    guard = 0;
    while (!(idle === 1'b1 && seen_busy === 1'b1) && guard < maxcyc) begin
      @(posedge clk);
      guard = guard + 1;
      if ((guard % 500000) == 0) begin
        $display("WAIT cyc=%0d npix=%0d", guard, npix);
        $fflush();
      end
    end
    repeat (256) @(posedge clk);

    // latch whatever the decoder says about geometry
    if (W_l == 16'd0) W_l = out_w;
    if (H_l == 16'd0) H_l = out_h;

    //-------------------------------------------------------------
    // Dump raster, row-major.
    //-------------------------------------------------------------
    for (i = 0; i < H_l; i = i + 1) begin
      for (j = 0; j < W_l; j = j + 1) begin
        if (fb[i*MAX_W + j] === 24'hxxxxxx)
          $fwrite(fd, "000000\n");
        else
          $fwrite(fd, "%06x\n", fb[i*MAX_W + j]);
      end
    end
    $fclose(fd);

    $display("OUT_WIDTH  %0d", W_l);
    $display("OUT_HEIGHT %0d", H_l);
    $display("OUT_PIXELS %0d", npix);
    $display("SIM_CYCLES %0d", guard);
    $display("TIMEOUT    %0d", (guard >= maxcyc));
    $finish;
  end

endmodule
