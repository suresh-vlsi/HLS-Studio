# Experimental Results and Verification Report

## 1. Objective

The experiments evaluate the implemented DFG-based HLS flow under different operator resource limits. The measured outputs include scheduled latency, HLS register count, allocated functional-unit count, RTL simulation status, and Yosys generic synthesis statistics.

The results below are transcribed from the project's `output/dse/dse_report.csv` and `output/dse/dse_report.json`.

## 2. Experimental environment

The development and reported runs used:

| Tool | Version / configuration |
|---|---|
| Python | 3.14.4 |
| Graphviz | 14.1.2 |
| Icarus Verilog | 12.0 |
| GTKWave | 3.3.126 |
| Yosys | 0.52 |
| Data width | 16 bits |
| DSE designs | `example.dfg`, `example_div.dfg` |
| Resource configurations | 4 per design |

The compiler uses Python standard-library modules. Icarus Verilog, Yosys, Graphviz, and GTKWave are separate system tools.

## 3. DSE configurations

| Configuration | ADD limit | SUB limit | MUL limit | DIV limit |
|---|---:|---:|---:|---:|
| A – Minimum | 1 | 1 | 1 | 1 |
| B – Parallel Add | 2 | 2 | 1 | 1 |
| C – Parallel Multiply | 2 | 2 | 2 | 1 |
| D – High Parallelism | 4 | 2 | 2 | 1 |

The limits are maximum available resource counts. The `functional_units` field in the report is the number of units actually allocated by the binding result; it is not necessarily equal to the sum of configured limits.

## 4. Results: `example.dfg`

| Configuration | Latency (cycles) | HLS registers | Allocated FUs | Yosys generic cells | Yosys FF cells | RTL simulation | Yosys |
|---|---:|---:|---:|---:|---:|---|---|
| A – Minimum | 5 | 3 | 2 | 1,381 | 67 | PASS | PASS |
| B – Parallel Add | 4 | 3 | 3 | 1,506 | 67 | PASS | PASS |
| C – Parallel Multiply | 4 | 3 | 3 | 1,506 | 67 | PASS | PASS |
| D – High Parallelism | 4 | 4 | 4 | 1,522 | 83 | PASS | PASS |

### Observations

1. Configurations B, C, and D reduce the schedule from five cycles to four cycles compared with A.
2. B and C have identical reported latency, HLS register count, allocated FU count, and Yosys generic cell count for this DFG.
3. D does not improve latency beyond four cycles and uses more HLS registers, allocated FUs, and generic cells than B/C.
4. For this example and these metrics, Config B is a useful latency/resource compromise.

## 5. Results: `example_div.dfg`

| Configuration | Latency (cycles) | HLS registers | Allocated FUs | Yosys generic cells | Yosys FF cells | RTL simulation | Yosys |
|---|---:|---:|---:|---:|---:|---|---|
| A – Minimum | 6 | 2 | 4 | 3,041 | 67 | PASS | PASS |
| B – Parallel Add | 6 | 2 | 4 | 3,041 | 67 | PASS | PASS |
| C – Parallel Multiply | 6 | 2 | 4 | 3,041 | 67 | PASS | PASS |
| D – High Parallelism | 6 | 2 | 4 | 3,041 | 67 | PASS | PASS |

### Observations

All four configurations produce the same reported results for this design. Increasing the resource limits in this experiment does not change the generated schedule or the reported synthesis statistics. The dependency structure and operation latencies constrain the schedule.

## 6. Overall verification summary

| Check | Recorded result |
|---|---:|
| DSE experiments | 8 |
| RTL simulations passed | 8 |
| RTL simulations failed | 0 |
| Yosys synthesis runs passed | 8 |
| Yosys synthesis runs failed | 0 |

The main compiler run also reported successful schedule/binding checks and a Python cycle-accurate simulation matching the DFG golden model.

## 7. Pareto analysis

The DSE report marks Pareto-optimal configurations using the objectives implemented in the current DSE script: scheduled latency, HLS register count, allocated functional units, and Yosys generic cell count.

For `example.dfg`, Config D is dominated by lower-resource alternatives at the same four-cycle latency. Configurations A, B, and C remain marked Pareto-optimal in the supplied report.

For `example_div.dfg`, all four configurations have identical reported metrics. They therefore remain equivalent non-dominated points in the current report rather than one being uniquely best.

## 8. Interpretation of synthesis statistics

Yosys generic cell counts are technology-independent synthesis statistics. They are not physical standard-cell area measurements. The project does not include a target standard-cell library, technology mapping to a specific process, placement, routing, power estimation, or static timing analysis.

The HLS register count and Yosys sequential-cell count measure different structures. For example, the HLS allocator reports three logical datapath registers for Config A of `example.dfg`, while Yosys reports 67 sequential cells in the complete generated RTL. These figures should not be interpreted as the same metric.

## 9. Architectural limitations

### 9.1 Division latency abstraction

The scheduler models DIV as a multi-cycle operation (three cycles in the current operation-latency model). The generated RTL uses the Verilog `/` operator. The current RTL therefore represents combinational division held within the scheduled operation occupancy; it is not an iterative or pipelined three-stage divider.

Consequently, the reported HLS schedule latency is not a measured physical divider latency or a timing guarantee.

### 9.2 Scope of synthesis

The Yosys flow reports generic synthesized cells. No technology-specific area, power, or timing claim is made.

### 9.3 Benchmark scope

The reported DSE matrix contains two arithmetic DFG examples and four resource configurations per example. Broader benchmark coverage would be required for general performance conclusions.

## 10. Reproducibility

From the project root in Ubuntu/WSL:

```bash
python -m compileall -q .
python main.py
python dse.py
```

The DSE configuration is in `dse_config.json`. Reports are written to `output/dse/dse_report.csv` and `output/dse/dse_report.json`. Per-experiment directories retain RTL, testbench, compile/simulation/Yosys logs, and VCD waveforms.

For a clean environment, create a virtual environment locally; do not include `.venv/` in the submission archive. Install the external executables separately and verify them with:

```bash
python --version
iverilog -V
yosys -V
dot -V
gtkwave --version
```

## 11. Conclusion

The submitted implementation demonstrates a working educational HLS flow from arithmetic DFG input through scheduling, binding, datapath/RTL generation, functional verification, DSE, generic Yosys synthesis, and compiler-driven visualization. In the recorded experiments, all eight RTL simulations and all eight Yosys runs passed. The results illustrate how resource constraints can affect schedule latency and implementation metrics, while also showing that additional resources do not necessarily improve a dependency-limited design.
