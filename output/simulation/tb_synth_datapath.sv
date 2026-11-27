// Auto-generated self-checking testbench
`timescale 1ns/1ps

module tb_datapath;

    parameter WIDTH = 16;
    parameter NUM_RANDOM = 50;

    logic clk = 1'b0;
    logic reset;
    logic done;
    logic [WIDTH-1:0] a;
    logic [WIDTH-1:0] b;
    logic [WIDTH-1:0] c;
    logic [WIDTH-1:0] d;
    logic [WIDTH-1:0] e;
    logic [WIDTH-1:0] f;
    logic [WIDTH-1:0] g;
    logic [WIDTH-1:0] h;
    logic [WIDTH-1:0] dut_y;
    logic [WIDTH-1:0] exp_x1;
    logic [WIDTH-1:0] exp_x2;
    logic [WIDTH-1:0] exp_x4;
    logic [WIDTH-1:0] exp_x6;
    logic [WIDTH-1:0] exp_x3;
    logic [WIDTH-1:0] exp_x5;
    logic [WIDTH-1:0] exp_y;
    logic valid;
    integer errors, tests, i, timeout;

    generated_datapath dut (
        .a(a),
        .b(b),
        .c(c),
        .d(d),
        .e(e),
        .f(f),
        .g(g),
        .h(h),
        .clk(clk),
        .reset(reset),
        .y(dut_y),
        .done(done)
    );

    always #5 clk = ~clk;

    // Golden model: same DFG evaluated with WIDTH-bit arithmetic.
    task compute_expected;
        begin
            valid = 1'b1;
            exp_x1 = a + b;
            exp_x2 = c + d;
            exp_x4 = e + f;
            exp_x6 = g * h;
            exp_x3 = exp_x1 * exp_x2;
            exp_x5 = exp_x3 + exp_x4;
            exp_y = exp_x5 + exp_x6;
        end
    endtask

    task run_vector;
        begin
            compute_expected;
            if (valid) begin
                tests = tests + 1;
                reset = 1'b1;
                repeat (2) @(posedge clk);
                #1 reset = 1'b0;
                timeout = 0;
                while (!done && timeout < 1000) begin
                    @(posedge clk);
                    timeout = timeout + 1;
                end
                #1;
                if (!done) begin
                    errors = errors + 1;
                    $display("FAIL: timeout waiting for done");
                end
                if (dut_y !== exp_y) begin
                    errors = errors + 1;
                    $display("FAIL: y = %0d, expected %0d", dut_y, exp_y);
                end
            end
        end
    endtask

    initial begin
        errors = 0;
        tests  = 0;
        reset  = 1'b1;

        // Directed vector: 1, 2, 3, ...
        a = 1;
        b = 2;
        c = 3;
        d = 4;
        e = 5;
        f = 6;
        g = 7;
        h = 8;
        run_vector;

        // Corner vector 1: all zeros
        a = '0;
        b = '0;
        c = '0;
        d = '0;
        e = '0;
        f = '0;
        g = '0;
        h = '0;
        run_vector;

        // Corner vector 2: all ones (maximum unsigned value)
        a = '1;
        b = '1;
        c = '1;
        d = '1;
        e = '1;
        f = '1;
        g = '1;
        h = '1;
        run_vector;

        // Corner vector 3: alternating bit patterns (width-generic)
        a = ({WIDTH{1'b1}} / 3);
        b = ({WIDTH{1'b1}} ^ ({WIDTH{1'b1}} / 3));
        c = ({WIDTH{1'b1}} / 3);
        d = ({WIDTH{1'b1}} ^ ({WIDTH{1'b1}} / 3));
        e = ({WIDTH{1'b1}} / 3);
        f = ({WIDTH{1'b1}} ^ ({WIDTH{1'b1}} / 3));
        g = ({WIDTH{1'b1}} / 3);
        h = ({WIDTH{1'b1}} ^ ({WIDTH{1'b1}} / 3));
        run_vector;

        // Corner vector 4: mixed low/high values
        a = 1'b1;
        b = ({WIDTH{1'b1}} - 1'b1);
        c = 1'b1;
        d = ({WIDTH{1'b1}} - 1'b1);
        e = 1'b1;
        f = ({WIDTH{1'b1}} - 1'b1);
        g = 1'b1;
        h = ({WIDTH{1'b1}} - 1'b1);
        run_vector;

        // Random vectors
        for (i = 0; i < NUM_RANDOM; i = i + 1) begin
            a = $urandom;
            b = $urandom;
            c = $urandom;
            d = $urandom;
            e = $urandom;
            f = $urandom;
            g = $urandom;
            h = $urandom;
            run_vector;
        end

        $display("======================================");
        $display("  HLS DATAPATH TEST: %0d vectors, %0d errors", tests, errors);
        if (errors == 0) $display("  RESULT: PASS");
        else             $display("  RESULT: FAIL");
        $display("======================================");
        $finish;
    end

    initial begin
        $dumpfile("output/simulation/synthesized_datapath.vcd");
        $dumpvars(0, tb_datapath);
    end

endmodule
