
"""
Automated Design Space Exploration for the HLS compiler.

For every DFG and resource configuration:
1. Run HLS.
2. Extract latency, register and FU counts.
3. Generate RTL and testbench.
4. Compile using Icarus Verilog.
5. Run simulation.
6. Preserve experiment artifacts.
7. Generate CSV and JSON reports.
8. Identify Pareto-optimal configurations.
"""

import argparse
import csv
import json
import re
import subprocess
import sys

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def run_command(command, log_file):
    """Execute a command and save its complete output."""

    try:
        result = subprocess.run(
            command,
            cwd=BASE_DIR,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        output = result.stdout
        return_code = result.returncode
    except FileNotFoundError as error:
        output = f"Executable not found: {error}"
        return_code = 127

    Path(log_file).write_text(
        output,
        encoding="utf-8"
    )

    return return_code, output


def resource_argument(resources):
    """Convert resource dictionary into CLI format."""

    return ",".join(
        f"{operation}={count}"
        for operation, count in resources.items()
    )


def extract_metrics(output):
    """Extract architecture metrics from HLS output."""

    latency_match = re.search(
        r"Constrained schedule latency:\s*(\d+)\s*cycles",
        output
    )

    if not latency_match:
        raise ValueError("Could not extract scheduling latency.")

    latency = int(latency_match.group(1))

    fu_section = re.search(
        r"Physical Functional Units:\s*\n(.*?)\n=",
        output,
        re.S
    )

    reg_section = re.search(
        r"Physical Registers:\s*\n(.*?)\n=",
        output,
        re.S
    )

    if not fu_section or not reg_section:
        raise ValueError("Could not extract FU/register information.")

    fu_count = len(
        re.findall(
            r"^\s*[A-Z]+\d+:\s",
            fu_section.group(1),
            re.M
        )
    )

    register_count = len(
        re.findall(
            r"^\s*R\d+:\s",
            reg_section.group(1),
            re.M
        )
    )

    return latency, register_count, fu_count


def run_yosys_synthesis(rtl_file, log_file):
    """Synthesize generated SystemVerilog and extract generic cell statistics."""

    rtl_file = Path(rtl_file).resolve()
    log_file = Path(log_file)

    if not rtl_file.exists():
        raise FileNotFoundError(f"RTL file not found: {rtl_file}")

    # Discover the actual top module rather than assuming its name.
    rtl_text = rtl_file.read_text(encoding="utf-8")
    module_match = re.search(
        r"^\s*module\s+([A-Za-z_$][A-Za-z0-9_$]*)",
        rtl_text,
        re.M
    )

    if not module_match:
        raise ValueError(f"Could not identify top module in {rtl_file}")

    top_module = module_match.group(1)

    # Quote the path because project directories may contain spaces.
    yosys_script = (
        f'read_verilog -sv "{rtl_file}"; '
        f"hierarchy -check -top {top_module}; "
        "proc; opt; techmap; opt; stat"
    )

    return_code, output = run_command(
        ["yosys", "-p", yosys_script],
        log_file
    )

    if return_code != 0 or "End of script." not in output:
        raise RuntimeError(
            f"Yosys synthesis failed. Inspect {log_file}"
        )

    # Extract the final generic cell total.
    cell_matches = re.findall(
        r"Number of cells:\s+(\d+)",
        output
    )

    if not cell_matches:
        raise ValueError("Could not extract Yosys total cell count.")

    total_cells = int(cell_matches[-1])

    # Count sequential cells from the final stat table.
    # Includes DFF, enabled DFF, resettable DFF and latch families.
    ff_count = 0
    stat_section = output.rsplit("Printing statistics.", 1)[-1]

    for cell_name, count in re.findall(
        r"^\s+(\$_[A-Za-z0-9_]+)\s+(\d+)\s*$",
        stat_section,
        re.M
    ):
        if re.match(r"^\$_(?:DFF|SDFF|ADFF|SDFFE|DLATCH)", cell_name):
            ff_count += int(count)

    return {
        "yosys_top_module": top_module,
        "yosys_cells": total_cells,
        "yosys_ff_cells": ff_count,
        "yosys_comb_cells": total_cells - ff_count,
    }


def is_pareto_optimal(candidate, experiments):
    """Minimize latency, HLS registers, allocated FUs and Yosys generic cells."""

    if candidate["status"] != "PASS":
        return False

    metrics = (
        "latency",
        "registers",
        "functional_units",
        "yosys_cells",
    )

    for other in experiments:

        if other is candidate or other["status"] != "PASS":
            continue

        # Equivalent points are retained here; report-level deduplication
        # would hide distinct resource configurations with equal outcomes.

        no_worse = all(
            other[key] <= candidate[key]
            for key in metrics
        )

        strictly_better = any(
            other[key] < candidate[key]
            for key in metrics
        )

        if no_worse and strictly_better:
            return False

    return True


def run_experiment(design, config, width, result_dir):

    design_name = Path(design).stem
    config_name = config["name"]

    experiment_name = f"{design_name}_{config_name}"

    experiment_dir = result_dir / experiment_name
    experiment_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 65)
    print(f"DESIGN        : {design_name}")
    print(f"CONFIGURATION : {config_name}")
    print("=" * 65)

    resources = config["resources"]

    # Validate resource configuration.
    if any(
        not isinstance(v, int) or isinstance(v, bool) or v < 1
        for v in resources.values()
    ):
        raise ValueError(
            f"Invalid resource configuration: {config_name}"
        )

    resource_spec = resource_argument(resources)

    experiment = {
        "design": design_name,
        "configuration": config_name,
        "resources": resource_spec,
        "resource_ADD": resources.get("ADD", 0),
        "resource_SUB": resources.get("SUB", 0),
        "resource_MUL": resources.get("MUL", 0),
        "resource_DIV": resources.get("DIV", 0),
        "latency": None,
        "registers": None,
        "functional_units": None,
        "simulation": "NOT RUN",
        "yosys_status": "NOT RUN",
        "yosys_top_module": None,
        "yosys_cells": None,
        "yosys_ff_cells": None,
        "yosys_comb_cells": None,
        "status": "FAIL",
    }

    # -------------------------------------------------
    # 1. Run HLS compiler
    # -------------------------------------------------

    command = [
        sys.executable,
        str(BASE_DIR / "main.py"),
        design,
        "--no-viz",
        "--width",
        str(width),
        "--resources",
        resource_spec,
    ]

    return_code, output = run_command(
        command,
        experiment_dir / "hls.log"
    )

    if return_code != 0:

        print("HLS compilation FAILED")
        print(output[-2000:])

        return experiment

    # -------------------------------------------------
    # 2. Extract architecture metrics
    # -------------------------------------------------

    try:

        latency, registers, fu_count = extract_metrics(output)

        experiment["latency"] = latency
        experiment["registers"] = registers
        experiment["functional_units"] = fu_count

    except ValueError as error:

        print(f"Metric extraction failed: {error}")

        return experiment

    # -------------------------------------------------
    # 3. Preserve generated RTL and testbench
    # -------------------------------------------------

    rtl_source = BASE_DIR / "output" / "datapath.v"
    tb_source = BASE_DIR / "tb" / "tb_datapath.sv"

    if not rtl_source.exists() or not tb_source.exists():

        print("Generated RTL or testbench is missing.")

        return experiment

    rtl_copy = experiment_dir / "datapath.v"
    tb_copy = experiment_dir / "tb_datapath.sv"

    rtl_copy.write_bytes(rtl_source.read_bytes())
    tb_copy.write_bytes(tb_source.read_bytes())

    # -------------------------------------------------
    # 4. Compile Verilog
    # -------------------------------------------------

    executable = experiment_dir / "simulation"

    return_code, compile_output = run_command(
        [
            "iverilog",
            "-g2012",
            "-Wall",
            "-o",
            str(executable),
            str(rtl_copy),
            str(tb_copy),
        ],
        experiment_dir / "compile.log"
    )

    if return_code != 0:

        print("RTL compilation FAILED")

        return experiment

    # -------------------------------------------------
    # 5. Run RTL simulation
    # -------------------------------------------------

    return_code, simulation_output = run_command(
        ["vvp", str(executable)],
        experiment_dir / "simulation.log"
    )

    if return_code != 0 or "RESULT: PASS" not in simulation_output:

        experiment["simulation"] = "FAIL"

        print("RTL simulation FAILED")

        return experiment

    experiment["simulation"] = "PASS"

    # -------------------------------------------------
    # 6. Yosys synthesis
    # -------------------------------------------------

    print("Running Yosys synthesis...")

    try:
        yosys_metrics = run_yosys_synthesis(
            rtl_copy,
            experiment_dir / "yosys.log"
        )

        experiment.update(yosys_metrics)
        experiment["yosys_status"] = "PASS"

        print(f"Yosys generic cells : {yosys_metrics['yosys_cells']}")
        print(f"Sequential cells    : {yosys_metrics['yosys_ff_cells']}")
        print(f"Combinational cells : {yosys_metrics['yosys_comb_cells']}")

    except (FileNotFoundError, RuntimeError, ValueError, OSError) as error:
        experiment["yosys_status"] = "FAIL"
        experiment["status"] = "FAIL"
        print(f"Yosys synthesis FAILED: {error}")
        return experiment

    experiment["status"] = "PASS"

    # -------------------------------------------------
    # 7. Preserve waveform
    # -------------------------------------------------

    vcd_source = BASE_DIR / "output" / "datapath.vcd"

    if vcd_source.exists():

        vcd_copy = experiment_dir / "datapath.vcd"
        vcd_copy.write_bytes(vcd_source.read_bytes())

    print(f"Latency       : {latency} cycles")
    print(f"Registers     : {registers}")
    print(f"Functional units: {fu_count}")
    print("RTL simulation: PASS")

    return experiment


def main():

    parser = argparse.ArgumentParser(
        description="Automated HLS Design Space Exploration"
    )

    parser.add_argument(
        "--config",
        default="dse_config.json",
        help="DSE configuration JSON"
    )

    args = parser.parse_args()

    config_path = BASE_DIR / args.config

    if not config_path.exists():

        sys.exit(f"Configuration file not found: {config_path}")

    config = json.loads(
        config_path.read_text(encoding="utf-8")
    )

    designs = config["designs"]
    configurations = config["configurations"]
    width = config.get("data_width", 16)

    result_dir = BASE_DIR / "output" / "dse"
    result_dir.mkdir(parents=True, exist_ok=True)

    experiments = []

    print("\n==============================================")
    print("       HLS DESIGN SPACE EXPLORATION")
    print("==============================================")

    print(f"Designs         : {len(designs)}")
    print(f"Configurations  : {len(configurations)}")
    print(f"Total experiments: {len(designs) * len(configurations)}")

    # Run every experiment.
    for design in designs:

        for configuration in configurations:

            result = run_experiment(
                design,
                configuration,
                width,
                result_dir
            )

            experiments.append(result)

    # Identify Pareto-optimal designs per DFG.
    for experiment in experiments:

        if experiment["status"] != "PASS":
            experiment["pareto_optimal"] = False
            continue

        same_design = [
            item for item in experiments
            if item["design"] == experiment["design"]
        ]

        experiment["pareto_optimal"] = is_pareto_optimal(
            experiment,
            same_design
        )

    # Save CSV report.
    csv_file = result_dir / "dse_report.csv"

    fields = [
        "design",
        "configuration",
        "resources",
        "resource_ADD",
        "resource_SUB",
        "resource_MUL",
        "resource_DIV",
        "latency",
        "registers",
        "functional_units",
        "simulation",
        "yosys_status",
        "yosys_top_module",
        "yosys_cells",
        "yosys_ff_cells",
        "yosys_comb_cells",
        "status",
        "pareto_optimal",
    ]

    with csv_file.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(file, fieldnames=fields)

        writer.writeheader()
        writer.writerows(experiments)

    # Save JSON report.
    json_file = result_dir / "dse_report.json"

    json_file.write_text(
        json.dumps(experiments, indent=4),
        encoding="utf-8"
    )

    # Final summary.
    passed = sum(
        item["status"] == "PASS"
        for item in experiments
    )

    print("\n==============================================")
    print("              DSE SUMMARY")
    print("==============================================")

    print(f"Total experiments : {len(experiments)}")
    print(f"Passed            : {passed}")
    print(f"Failed            : {len(experiments) - passed}")

    print("\nDESIGN                 CONFIGURATION                 LATENCY  REG  FU  STATUS")

    for item in experiments:

        print(
            f"{item['design']:<23}"
            f"{item['configuration']:<30}"
            f"{str(item['latency']):<9}"
            f"{str(item['registers']):<5}"
            f"{str(item['functional_units']):<4}"
            f"{item['status']}"
        )

    print("\nPareto-optimal configurations:")

    for item in experiments:

        if item["pareto_optimal"]:

            print(
                f"  {item['design']}: "
                f"{item['configuration']}"
            )

    print("\nYOSYS SYNTHESIS SUMMARY")
    print("-" * 90)

    for item in experiments:
        print(
            f"{item['design']:<18}"
            f"{item['configuration']:<32}"
            f"Cells: {str(item['yosys_cells']):<8}"
            f"FF: {str(item['yosys_ff_cells']):<6}"
            f"{item['yosys_status']}"
        )

    print("\nReports:")
    print(csv_file)
    print(json_file)

    print("\n==============================================")

    if passed != len(experiments):
        print("DSE completed with failures; returning non-zero exit status.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
