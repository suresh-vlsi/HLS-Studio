
#!/bin/bash

set -euo pipefail

echo "======================================"
echo "       HLS REGRESSION FRAMEWORK"
echo "======================================"

mkdir -p output/regression

DFGS=(
    "input/example.dfg"
    "input/example_div.dfg"
)

for DFG in "${DFGS[@]}"; do

    NAME=$(basename "$DFG" .dfg)

    echo ""
    echo "======================================"
    echo "Testing: $DFG"
    echo "======================================"

    # Step 1: Run HLS compiler
    python main.py "$DFG" --no-viz \
        2>&1 | tee "output/regression/${NAME}_hls.log"

    # Step 2: Preserve generated RTL and testbench
    cp output/datapath.v \
       "output/regression/${NAME}_datapath.v"

    cp tb/tb_datapath.sv \
       "output/regression/${NAME}_tb.sv"

    # Step 3: Compile RTL
    iverilog -g2012 -Wall \
        -o "output/regression/${NAME}_sim" \
        output/datapath.v \
        tb/tb_datapath.sv

    # Step 4: Execute simulation
    vvp "output/regression/${NAME}_sim" \
        | tee "output/regression/${NAME}_simulation.log"

    # Step 5: Preserve waveform
    cp output/datapath.vcd \
       "output/regression/${NAME}.vcd"

    # Step 6: Check test result
    if grep -q "RESULT: PASS" \
        "output/regression/${NAME}_simulation.log"; then

        echo "PASS: $NAME"

    else

        echo "FAIL: $NAME"
        exit 1

    fi

done

echo ""
echo "======================================"
echo " ALL HLS REGRESSION TESTS COMPLETED"
echo "======================================"
