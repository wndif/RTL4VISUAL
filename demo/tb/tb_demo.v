`timescale 1ns/1ps
// Drives the demo design over a 32x32 raster and writes frame.pgm (P5).
module tb_demo;
  reg clk = 0;
  reg rst = 1;
  reg [4:0] x = 0;
  reg [4:0] y = 0;
  wire [7:0] px;
  integer fd;
  integer i, j;

  demo_top dut(.clk(clk), .rst(rst), .x(x), .y(y), .px(px));

  always #1 clk = ~clk;

  initial begin
    fd = $fopen("frame.pgm", "wb");
    if (fd == 0) begin
      $display("TB_ERROR: cannot open frame.pgm");
      $finish;
    end
    $fwrite(fd, "P5\n32 32\n255\n");
    repeat (2) @(posedge clk);
    rst = 0;
    for (j = 0; j < 32; j = j + 1) begin
      for (i = 0; i < 32; i = i + 1) begin
        x = i;
        y = j;
        @(posedge clk);
        @(posedge clk);
        $fwrite(fd, "%c", px);
      end
    end
    $fclose(fd);
    $finish;
  end
endmodule
