`timescale 1ns/1ps
// Harness for the display-timing carrier: the LCD driver is exercised directly,
// with the colour-bar test card generated in the testbench from the pixel
// coordinates the driver itself produces.  This avoids the vendor BRAM IP that
// the repository's display module instantiates.
module tb;
  parameter W = 800;
  parameter H = 480;

  reg sys_clk = 0;
  reg sys_rst_n = 0;

  wire [10:0] pixel_xpos, pixel_ypos, h_disp, v_disp;
  wire data_req, lcd_de, lcd_hs, lcd_vs, lcd_bl, lcd_clk, lcd_rst;
  wire [23:0] lcd_rgb;
  reg [23:0] pixel_data;

  integer fd;
  integer cnt = 0;
  integer guard = 0;

  always #10 sys_clk = ~sys_clk;   // 50 MHz

  lcd_driver dut (
    .lcd_pclk(sys_clk),
    .rst_n(sys_rst_n),
    .pixel_data(pixel_data),
    .pixel_xpos(pixel_xpos),
    .pixel_ypos(pixel_ypos),
    .h_disp(h_disp),
    .v_disp(v_disp),
    .data_req(data_req),
    .lcd_de(lcd_de),
    .lcd_hs(lcd_hs),
    .lcd_vs(lcd_vs),
    .lcd_bl(lcd_bl),
    .lcd_clk(lcd_clk),
    .lcd_rst(lcd_rst),
    .lcd_rgb(lcd_rgb)
  );

  // eight vertical colour bars, 100 pixels wide
  always @(*) begin
    case (pixel_xpos / 100)
      0: pixel_data = 24'hFFFFFF;
      1: pixel_data = 24'hFFFF00;
      2: pixel_data = 24'h00FFFF;
      3: pixel_data = 24'h00FF00;
      4: pixel_data = 24'hFF00FF;
      5: pixel_data = 24'hFF0000;
      6: pixel_data = 24'h0000FF;
      default: pixel_data = 24'h000000;
    endcase
  end

  always @(posedge sys_clk) begin
    if (sys_rst_n && lcd_de && cnt < W*H) begin
      $fwrite(fd, "%06x\n", lcd_rgb);
      cnt = cnt + 1;
    end
  end

  initial begin
    fd = $fopen("out.txt", "w");
    sys_rst_n = 0;
    repeat (20) @(posedge sys_clk);
    sys_rst_n = 1;
    guard = 0;
    while (cnt < W*H && guard < 6_000_000) begin
      @(posedge sys_clk);
      guard = guard + 1;
    end
    repeat (10) @(posedge sys_clk);
    $fclose(fd);
    $display("LCD_PIXELS %0d CYCLES %0d", cnt, guard);
    $finish;
  end
endmodule
