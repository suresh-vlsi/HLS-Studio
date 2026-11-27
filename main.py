
"""
Main HLS compiler driver.

Flow:
DFG
 -> Dependency analysis
 -> ASAP / ALAP scheduling
 -> Resource-constrained list scheduling
 -> Functional-unit binding
 -> Register allocation
 -> Datapath generation
 -> MUX and control generation
 -> Netlist generation
 -> Python verification
 -> Verilog RTL and testbench generation
 -> DFG visualization
"""

import argparse
import os
import subprocess
import sys

from dfg import parse_dfg, DFGError

from scheduler import (
    asap_schedule,
    display_asap_schedule,
    alap_schedule,
    display_alap_schedule,
    get_latency,
)

from resources import (
    parse_resource_limits,
    display_resource_limits,
)

from list_scheduler import (
    list_schedule,
    display_list_schedule,
)

from fu_binding import (
    bind_functional_units,
    display_fu_binding,
)

from register_binding import (
    find_variable_live_ranges,
    allocate_registers,
    display_register_binding,
)

from datapath import (
    generate_datapath,
    display_datapath,
)

from mux_control import (
    generate_mux_controls,
    display_mux_controls,
)

from netlist import (
    generate_netlist,
    display_netlist,
)

from verilog_generator import (
    generate_verilog,
    generate_testbench,
)

from verify import (
    check_schedule,
    simulate_check,
)

from constant_propagation import optimize_constants
from common_subexpression import eliminate_common_subexpressions

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def banner(text):
    print("\n" + "=" * 40)
    print(text)
    print("=" * 40)


def main():

    # ---------------------------------------------------------
    # COMMAND-LINE ARGUMENTS
    # ---------------------------------------------------------

    parser = argparse.ArgumentParser(
        description=(
            "DFG-based high-level synthesis: "
            "DFG -> scheduled, bound datapath -> Verilog."
        )
    )

    parser.add_argument(
        "input",
        nargs="?",
        default=os.path.join(
            BASE_DIR,
            "input",
            "example.dfg"
        ),
        help="DFG input file (default: input/example.dfg)",
    )

    parser.add_argument(
        "--no-viz",
        action="store_true",
        help="Skip Graphviz visualization",
    )

    parser.add_argument(
        "--width",
        type=int,
        default=16,
        help="Data width used by verification (default: 16)",
    )

    parser.add_argument(
        "--resources",
        type=str,
        default=None,
        help=(
            "Functional-unit limits. "
            "Example: ADD=2,MUL=1,SUB=2,DIV=1"
        ),
    )

    args = parser.parse_args()

    if args.width < 1:
        parser.error("--width must be a positive integer")

    # ---------------------------------------------------------
    # STEP 1: RESOURCE CONFIGURATION
    # ---------------------------------------------------------

    try:

        resource_limits = parse_resource_limits(
            args.resources
        )

    except ValueError as error:

        parser.error(str(error))

    display_resource_limits(resource_limits)

    # ---------------------------------------------------------
    # STEP 2: DFG PARSING AND VALIDATION
    # ---------------------------------------------------------

    try:

        dfg = parse_dfg(args.input)

    except (DFGError, ValueError, OSError) as error:

        sys.exit(f"error: {error}")

    for warning in dfg.warnings:
        print(f"warning: {warning}")

    # ---------------------------------------------------------
    # STEP 2A: CONSTANT PROPAGATION AND SIMPLIFICATION
    # ---------------------------------------------------------

    original_count = len(dfg.nodes)
    cp_stats = optimize_constants(dfg, width=args.width)

    print("\\n========== CONSTANT PROPAGATION ==========")
    print(f"Operations before optimization : {original_count}")
    print(f"Constant expressions folded    : {cp_stats['folded']}")
    print(f"Algebraic simplifications      : {cp_stats['simplified']}")

    if cp_stats["constants"]:
        print(f"Known constants                : {cp_stats['constants']}")

    if cp_stats["aliases"]:
        print(f"Resolved aliases               : {cp_stats['aliases']}")

    print(f"Operations after CP            : {len(dfg.nodes)}")
    print("============================================")

    # ---------------------------------------------------------
    # STEP 2B: COMMON SUBEXPRESSION ELIMINATION
    # ---------------------------------------------------------

    cse_stats = eliminate_common_subexpressions(dfg)

    print("\\n========== COMMON SUBEXPRESSION ELIMINATION ==========")
    print(f"Duplicate expressions removed : {cse_stats['removed']}")
    print(f"Removed node IDs               : {cse_stats['removed_ids']}")
    if cse_stats["aliases"]:
        print(f"Resolved aliases               : {cse_stats['aliases']}")
    print(f"Operations after CSE           : {cse_stats['remaining']}")
    print("======================================================")

    # ---------------------------------------------------------
    # STEP 2C: DEAD CODE ELIMINATION
    # ---------------------------------------------------------

    before_dce = len(dfg.nodes)
    dce_removed = dfg.eliminate_dead_code()

    print("\\n========== DEAD CODE ELIMINATION ==========")
    print(f"Operations before DCE : {before_dce}")
    print(f"Operations removed    : {len(dce_removed)}")
    print(f"Operations remaining  : {len(dfg.nodes)}")

    if dce_removed:
        print("Removed nodes:")
        for node in dce_removed:
            print(f"  {node.node_id}: {node.operation} -> {node.output}")
    else:
        print("No dead operations detected.")

    print("============================================")

    dfg.display()
    dfg.display_dependencies()

    print("========== TOPOLOGICAL ORDER ==========")

    print(
        " -> ".join(
            node.node_id
            for node in dfg.topological_sort()
        )
    )

    print("========================================")

    # ---------------------------------------------------------
    # STEP 3: ASAP SCHEDULING
    # ---------------------------------------------------------

    asap_schedule(dfg)

    display_asap_schedule(dfg)

    latency = max(
        node.asap + get_latency(node.operation) - 1
        for node in dfg.nodes
    )

    print(
        f"\nOverall schedule latency "
        f"(unconstrained): {latency} cycles"
    )

    # ---------------------------------------------------------
    # STEP 4: ALAP SCHEDULING AND MOBILITY
    # ---------------------------------------------------------

    alap_schedule(dfg, latency)

    display_alap_schedule(dfg)

    # ---------------------------------------------------------
    # STEP 5: RESOURCE-CONSTRAINED LIST SCHEDULING
    # ---------------------------------------------------------

    print("\nSelected resource constraints:")

    for operation, count in resource_limits.items():

        print(f"  {operation}: {count}")

    try:

        schedule, scheduled = list_schedule(
            dfg,
            resource_limits
        )

    except RuntimeError as error:

        sys.exit(f"error: {error}")

    display_list_schedule(
        schedule,
        scheduled
    )

    final_latency = max(
        scheduled[node.node_id]
        + get_latency(node.operation)
        - 1
        for node in dfg.nodes
    )

    print(
        f"Constrained schedule latency: "
        f"{final_latency} cycles\n"
    )

    # ---------------------------------------------------------
    # STEP 6: FUNCTIONAL-UNIT BINDING
    # ---------------------------------------------------------

    try:

        binding = bind_functional_units(
            schedule,
            resource_limits
        )

    except RuntimeError as error:

        sys.exit(f"error: {error}")

    display_fu_binding(
        schedule,
        binding
    )

    # ---------------------------------------------------------
    # STEP 7: REGISTER ALLOCATION
    # ---------------------------------------------------------

    live_ranges = find_variable_live_ranges(
        dfg,
        scheduled
    )

    registers = allocate_registers(
        live_ranges
    )

    display_register_binding(
        live_ranges,
        registers
    )

    # ---------------------------------------------------------
    # STEP 8: DATAPATH GENERATION
    # ---------------------------------------------------------

    datapath = generate_datapath(
        dfg,
        schedule,
        binding,
        registers
    )

    display_datapath(datapath)

    # ---------------------------------------------------------
    # STEP 9: MUX AND CONTROL GENERATION
    # ---------------------------------------------------------

    controls = generate_mux_controls(
        dfg,
        schedule,
        binding,
        registers
    )

    display_mux_controls(controls)

    # ---------------------------------------------------------
    # STEP 10: NETLIST GENERATION
    # ---------------------------------------------------------

    netlist = generate_netlist(
        dfg,
        schedule,
        binding,
        registers,
        controls
    )

    display_netlist(netlist)

    # ---------------------------------------------------------
    # STEP 11: PYTHON MODEL VERIFICATION
    # ---------------------------------------------------------

    banner("VERIFICATION (Python model)")

    problems = check_schedule(
        dfg,
        scheduled,
        binding,
        resource_limits=resource_limits
    )

    problems += simulate_check(
        dfg,
        controls,
        registers,
        width=args.width
    )

    if problems:

        for problem in problems:
            print(f"  FAIL: {problem}")

        sys.exit(
            "error: synthesized datapath "
            "does not match the DFG"
        )

    print("  schedule / binding checks : OK")

    print(
        "  cycle-accurate simulation : OK "
        "(matches DFG golden model)"
    )

    # ---------------------------------------------------------
    # STEP 12: VERILOG RTL GENERATION
    # ---------------------------------------------------------

    output_dir = os.path.join(
        BASE_DIR,
        "output"
    )

    testbench_dir = os.path.join(
        BASE_DIR,
        "tb"
    )

    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(testbench_dir, exist_ok=True)

    verilog_file = generate_verilog(
        dfg,
        schedule,
        binding,
        registers,
        controls,
        filename=os.path.join(
            output_dir,
            "datapath.v"
        ),
    )

    tb_file = generate_testbench(
        dfg,
        filename=os.path.join(
            testbench_dir,
            "tb_datapath.sv"
        )
    )

    banner("VERILOG GENERATED")

    print(f"RTL       : {verilog_file}")
    print(f"Testbench : {tb_file}")

    # ---------------------------------------------------------
    # STEP 13: LIVE COMPILER VISUALIZATIONS
    # ---------------------------------------------------------

    if args.no_viz:
        return

    banner("GENERATING LIVE COMPILER VISUALIZATIONS")

    try:
        from visualizer import generate_compiler_visualizations

        docs_dir = os.path.join(BASE_DIR, "docs")
        generated = generate_compiler_visualizations(
            dfg=dfg,
            schedule=schedule,
            scheduled=scheduled,
            fu_binding=binding,
            live_ranges=live_ranges,
            registers=registers,
            datapath=datapath,
            output_directory=docs_dir,
        )

        for name, paths in generated.items():
            if name == "dfg_auto":
                continue
            print(f"  {name}: PNG / SVG / DOT generated")
        print(f"Visualization directory: {docs_dir}")

    except (subprocess.CalledProcessError, OSError, KeyError, ValueError) as error:
        print(f"\nWARNING: visualization generation failed: {error}")



if __name__ == "__main__":

    main()
