# DFG-Based High-Level Synthesis (HLS) Compiler

A Python-based educational High-Level Synthesis compiler that accepts an arithmetic Data Flow Graph (DFG), performs scheduling and resource/register binding, generates a datapath and Verilog RTL, and supports simulation, synthesis analysis, design-space exploration, and compiler-driven visualization.

## 1. Implemented flow

```text
DFG input
   |
   v
Parsing and dependency analysis
   |
   v
Topological order / ASAP / ALAP analysis
   |
   v
Resource-constrained list scheduling
   |
   v
Functional-unit binding
   |
   v
Register allocation and binding
   |
   v
MUX/control and datapath construction
   |
   v
Netlist representation and Verilog generation
   |
   +--> Python functional verification
   |
   +--> Icarus Verilog simulation and VCD waveform
   |
   +--> Graphviz visualizations (PNG / SVG / DOT)
   |
   +--> DSE and Yosys generic synthesis statistics
```

## 2. Repository layout

```text
CAD assign/
├── input/
│   ├── example.dfg
│   └── example_div.dfg
├── tb/
│   ├── tb_datapath.sv
│   ├── tb_example1.sv
│   └── tb_example_div.sv
├── docs/
│   ├── dfg.{dot,png,svg}
│   ├── dfg_auto.{dot,png,svg}
│   ├── scheduled_dfg.{dot,png,svg}
│   ├── fu_binding.{dot,png,svg}
│   ├── register_binding.{dot,png,svg}
│   ├── datapath_architecture.{dot,png,svg}
│   └── bound_datapath.{dot,png,svg}
├── output/
│   ├── datapath.v
│   ├── selected VCD waveforms and RTL snapshots
│   ├── regression/
│   └── dse/
│       ├── dse_report.csv
│       ├── dse_report.json
│       └── per-experiment RTL, testbench, logs and VCDs
├── dfg.py
├── scheduler.py
├── list_scheduler.py
├── resources.py
├── fu_binding.py
├── register_binding.py
├── mux_control.py
├── datapath.py
├── netlist.py
├── verilog_generator.py
├── verify.py
├── visualizer.py
├── dse.py
├── dse_config.json
├── main.py
├── regression.sh
├── requirements.txt
├── README.md
└── RESULTS.md
```

## 3. Input format

A DFG file declares primary inputs, operations, and outputs. Each operation has the form:

```text
NODE: <node_id> <operation> <input1> <input2> <output>
```

Example:

```text
INPUTS: a,b,c,d,e,f,g,h
NODE: N1 ADD a b x1
NODE: N2 ADD c d x2
NODE: N3 MUL x1 x2 x3
NODE: N4 ADD e f x4
NODE: N5 ADD x3 x4 x5
NODE: N6 MUL g h x6
NODE: N7 ADD x5 x6 y
OUTPUTS: y
```

The second design, `input/example_div.dfg`, exercises DIV and SUB operations as well as a multi-cycle scheduling case.

## 4. Source module responsibilities

| File | Responsibility |
|---|---|
| `dfg.py` | DFG representation, parsing, dependency construction and golden evaluation |
| `scheduler.py` | ASAP and ALAP scheduling analysis |
| `list_scheduler.py` | Resource-constrained list scheduling |
| `resources.py` | Resource-limit parsing and operation definitions |
| `fu_binding.py` | Mapping scheduled operations to physical functional units |
| `register_binding.py` | Variable live ranges and physical register allocation |
| `mux_control.py` | Operand selection and control information |
| `datapath.py` | Datapath representation |
| `netlist.py` | Textual netlist representation |
| `verilog_generator.py` | RTL and testbench generation |
| `verify.py` | Schedule/binding checks and Python cycle-level functional verification |
| `visualizer.py` | Graphviz visualizations generated from compiler data |
| `dse.py` | Runs configured design/resource experiments and collects results |
| `main.py` | Main HLS compiler driver |

## 5. Run the compiler

The project was developed and exercised in Ubuntu under WSL. From the project root:

```bash
python -m compileall -q .
python main.py
```

To process the second input:

```bash
python main.py input/example_div.dfg
```

To skip Graphviz rendering:

```bash
python main.py --no-viz
```

The compiler generates RTL under `output/`, a testbench under `tb/`, and diagrams under `docs/`.

## 6. Run RTL simulation

With Icarus Verilog installed:

```bash
iverilog -g2012 -Wall -o output/sim output/datapath.v tb/tb_datapath.sv
vvp output/sim
```

The generated testbench checks the DUT against a DFG-derived reference model using directed and randomized input vectors. The run recorded in `RESULTS.md` passed all 8 DSE experiment simulations.

To inspect a waveform:

```bash
gtkwave output/datapath.vcd
```

## 7. Run design-space exploration and synthesis

```bash
python dse.py
```

The experiment matrix is configured in `dse_config.json`. The report files are:

- `output/dse/dse_report.csv`
- `output/dse/dse_report.json`

Each experiment retains its generated RTL, testbench, logs, and waveform. Yosys is run with a generic synthesis flow and reports generic cell and sequential-cell counts.

## 8. Automatic visualizations

A normal `main.py` run generates six views from the compiler's current DFG, schedule, binding, and datapath data:

| Output | Content |
|---|---|
| `dfg` | Parsed data-flow graph |
| `scheduled_dfg` | Resource-constrained schedule by cycle |
| `fu_binding` | Operations assigned to physical functional units |
| `register_binding` | Logical variable live ranges and physical registers |
| `datapath_architecture` | Bound datapath structure |
| `bound_datapath` | Compatibility view of the bound datapath |

Each view is emitted as Graphviz `.dot`, `.svg`, and `.png` files in `docs/`.

## 9. External tools

The core Python compiler uses the Python standard library. The complete flow additionally uses:

- Icarus Verilog (`iverilog`, `vvp`) for RTL simulation
- Yosys for generic synthesis statistics
- Graphviz (`dot`) for PNG/SVG rendering
- GTKWave for optional waveform inspection

See `requirements.txt` for this distinction. These tools are external executables, not Python packages installed by `pip`.

## 12. DieHard HLS Studio UI

A dark EDA-style Streamlit interface is available in `app.py`. It wraps the existing compiler rather than replacing its algorithms.

```bash
pip install -r requirements.txt
streamlit run app.py
```

The workspace includes DFG import/exploration, HLS execution, schedule and binding inspection, compiler-generated architecture views, RTL viewing/download, RTL simulation (when Icarus is installed), DSE execution/results, and report access.

See `CLOUD_DEPLOYMENT.md` for Docker and Render deployment instructions. The Docker image includes Graphviz, Icarus Verilog and Yosys for the complete flow.
