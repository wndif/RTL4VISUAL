// A deliberately small design that still contains one node of every kind the
// nine-class taxonomy mutates: declarations with ranges, an instance, an if
// with a conjunction, a case statement, part-selects, array (pointer) accesses,
// nonblocking assignments and a clock edge.
module demo_top(
  input clk,
  input rst,
  input [4:0] x,
  input [4:0] y,
  output reg [7:0] px
);
  reg [8:0] acc;
  reg [7:0] mem [0:31];
  wire [8:0] sum;

  demo_cell u_cell(.a(acc[7:0]), .b({3'b000, y}), .s(sum));

  always @(posedge clk) begin
    if (rst)
      acc <= 9'd0;
    else if (x > 5'd0 && y > 5'd0)
      case (x[1:0])
        2'b00: acc <= acc + 9'd1;
        2'b01: acc <= {1'b0, mem[y]};
        2'b10: acc <= sum;
        default: acc <= acc - 9'd1;
      endcase
    else
      acc <= acc + 9'd2;
    mem[x] <= acc[7:0];
  end

  always @(posedge clk)
    px <= mem[y] + acc[7:0] + {3'b000, x};
endmodule
