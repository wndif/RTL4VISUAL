`timescale 1ns/1ps
// Streaming harness for the pixel-stream carrier (ps_kernel_control + ps_gaussian).
// The kernel controller requests pixels through o_req; the driver paces itself.
// A stall detector ends the run early when the design stops making progress.
module tb;
  parameter W = 512;
  parameter H = 384;
  parameter STALL = 8192;

  reg clk = 0;
  reg rstn = 0;
  reg [7:0] din = 0;
  reg din_valid = 0;

  wire req;
  wire [23:0] r0, r1, r2;
  wire vld;
  wire [7:0] dout;
  wire dvalid;

  reg [7:0] img [0:W*H-1];
  integer i;
  integer n;
  integer fd;
  integer ocnt;
  integer guard;
  integer lastcnt;
  integer nofeed;

  always #5 clk = ~clk;

  ps_kernel_control #(.LINE_LENGTH(W), .LINE_COUNT(H), .DATA_WIDTH(8)) kc (
    .i_clk(clk), .i_rstn(rstn),
    .i_data(din), .i_valid(din_valid), .o_req(req),
    .o_r0_data(r0), .o_r1_data(r1), .o_r2_data(r2), .o_valid(vld)
  );

  ps_gaussian dut (
    .i_clk(clk), .i_rstn(rstn),
    .i_r0_data(r0), .i_r1_data(r1), .i_r2_data(r2), .i_valid(vld),
    .o_data(dout), .o_valid(dvalid)
  );

  always @(posedge clk) begin
    if (dvalid && !$isunknown(dout)) begin
      $fwrite(fd, "%0d\n", dout);
      ocnt = ocnt + 1;
    end
  end

  initial begin
    ocnt = 0;
    guard = 0;
    nofeed = 0;
    $readmemh("stim.hex", img);
    fd = $fopen("out.txt", "w");
    rstn = 0;
    din_valid = 0;
    repeat (8) @(negedge clk);
    rstn = 1;
    // feed the frame plus padding rows, paced on o_req
    n = (H + 6) * W;
    i = 0;
    while (i < n && guard < 3_000_000) begin
      @(negedge clk);
      if (req) begin
        din = (i < W*H) ? img[i] : img[W*H-1];
        din_valid = 1;
        i = i + 1;
        nofeed = 0;
      end else begin
        din_valid = 0;
        nofeed = nofeed + 1;
      end
      guard = guard + 1;
      if (nofeed > STALL) guard = 3_000_000;   // upstream stalled
    end
    din_valid = 0;
    // drain until the frame is complete or the design stops producing
    lastcnt = -1;
    while (ocnt < W*H && guard < 4_000_000) begin
      @(negedge clk);
      guard = guard + 1;
      if (ocnt != lastcnt) begin
        lastcnt = ocnt;
        nofeed = 0;
      end else begin
        nofeed = nofeed + 1;
      end
      if (nofeed > STALL) guard = 4_000_000;
    end
    $fclose(fd);
    $display("OUTPUT_PIXELS %0d FED %0d", ocnt, i);
    $finish;
  end
endmodule
