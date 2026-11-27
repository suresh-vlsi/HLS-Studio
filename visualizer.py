import os
import re
import subprocess
import sys


# ============================================================
# DFG PARSER
# ============================================================

def parse_dfg(filename):
    """
    Parse the HLS DFG file.

    Expected format:

        INPUTS: a,b,c,d,e,f,g,h

        NODE: N1 ADD a b x1
        NODE: N2 ADD c d x2
        NODE: N3 MUL x1 x2 x3
        NODE: N4 ADD e f x4
        NODE: N5 ADD x3 x4 x5
        NODE: N6 MUL g h x6
        NODE: N7 ADD x5 x6 y

        OUTPUTS: y
    """

    operations = []
    primary_inputs = []
    declared_outputs = []

    with open(filename, "r") as file:

        for raw_line in file:

            line = raw_line.strip()

            # ------------------------------------------------
            # Ignore empty lines
            # ------------------------------------------------

            if not line:
                continue

            # ------------------------------------------------
            # Ignore comments
            # ------------------------------------------------

            if line.startswith("#"):
                continue

            # ------------------------------------------------
            # Parse INPUTS
            # ------------------------------------------------

            if line.startswith("INPUTS:"):

                values = line.split(":", 1)[1]

                primary_inputs = [
                    x.strip()
                    for x in values.split(",")
                    if x.strip()
                ]

                continue

            # ------------------------------------------------
            # Parse OUTPUTS
            # ------------------------------------------------

            if line.startswith("OUTPUTS:"):

                values = line.split(":", 1)[1]

                declared_outputs = [
                    x.strip()
                    for x in values.split(",")
                    if x.strip()
                ]

                continue

            # ------------------------------------------------
            # Parse NODE
            # ------------------------------------------------

            if line.startswith("NODE:"):

                parts = line.split()

                # Expected:
                #
                # NODE: N1 ADD a b x1
                #
                # parts:
                # 0      1  2   3 4 5
                # NODE:  N1 ADD a b x1

                if len(parts) != 6:

                    print(
                        f"WARNING: Invalid NODE line:\n"
                        f"  {line}"
                    )

                    continue

                node = parts[1]
                operation = parts[2].upper()
                input_a = parts[3]
                input_b = parts[4]
                output = parts[5]

                operations.append({
                    "node": node,
                    "op": operation,
                    "inputs": [input_a, input_b],
                    "output": output
                })

    return operations, primary_inputs, declared_outputs


# ============================================================
# GRAPHVIZ NODE STYLE
# ============================================================

def get_operation_style(operation):

    operation = operation.upper()

    if operation == "ADD":

        return (
            "ADD",
            "lightblue"
        )

    if operation == "SUB":

        return (
            "SUB",
            "lightblue"
        )

    if operation == "MUL":

        return (
            "MUL",
            "lightgreen"
        )

    if operation == "DIV":

        return (
            "DIV",
            "lightyellow"
        )

    return (
        operation,
        "lightgray"
    )


# ============================================================
# GENERATE DOT
# ============================================================

def generate_dot(
    operations,
    primary_inputs,
    declared_outputs,
    dot_file
):

    lines = []

    # --------------------------------------------------------
    # Graph header
    # --------------------------------------------------------

    lines.append("digraph DFG {")
    lines.append("")
    lines.append("    rankdir=LR;")
    lines.append("    splines=ortho;")
    lines.append("    nodesep=0.7;")
    lines.append("    ranksep=1.0;")
    lines.append("")

    lines.append("    graph [")
    lines.append('        fontname="Arial",')
    lines.append(
        '        label="Data Flow Graph (DFG) — Automatic Visualization",'
    )
    lines.append("        labelloc=t,")
    lines.append("        fontsize=20,")
    lines.append("        pad=0.3")
    lines.append("    ];")
    lines.append("")

    lines.append("    node [")
    lines.append('        fontname="Arial",')
    lines.append("        fontsize=10")
    lines.append("    ];")
    lines.append("")

    lines.append("    edge [")
    lines.append('        fontname="Arial",')
    lines.append("        fontsize=9,")
    lines.append("        arrowsize=0.7")
    lines.append("    ];")
    lines.append("")

    # --------------------------------------------------------
    # Primary input nodes
    # --------------------------------------------------------

    for signal in primary_inputs:

        safe_name = re.sub(
            r"[^A-Za-z0-9_]",
            "_",
            signal
        )

        lines.append(
            f'    IN_{safe_name} '
            f'[shape=circle, '
            f'label="{signal}", '
            f'fillcolor="white", '
            f'style="filled"];'
        )

    lines.append("")

    # --------------------------------------------------------
    # Operation nodes
    # --------------------------------------------------------

    for item in operations:

        node = item["node"]
        operation = item["op"]
        output = item["output"]

        operation_label, fill_color = get_operation_style(
            operation
        )

        label = (
            f"{node}\\n"
            f"{operation_label}\\n"
            f"{output}"
        )

        lines.append(
            f'    {node} ['
            f'shape=box, '
            f'style="rounded,filled", '
            f'label="{label}", '
            f'fillcolor="{fill_color}", '
            f'penwidth=1.5'
            f'];'
        )

    lines.append("")

    # --------------------------------------------------------
    # Determine outputs
    # --------------------------------------------------------

    produced_values = {
        item["output"]
        for item in operations
    }

    consumed_values = {
        signal
        for item in operations
        for signal in item["inputs"]
    }

    # Use explicitly declared outputs when available.
    if declared_outputs:

        final_outputs = declared_outputs

    else:

        final_outputs = sorted(
            produced_values - consumed_values
        )

    # --------------------------------------------------------
    # Output nodes
    # --------------------------------------------------------

    for signal in final_outputs:

        safe_name = re.sub(
            r"[^A-Za-z0-9_]",
            "_",
            signal
        )

        lines.append(
            f'    OUT_{safe_name} '
            f'[shape=doublecircle, '
            f'label="{signal}", '
            f'fillcolor="lightcyan", '
            f'style="filled"];'
        )

    lines.append("")

    # --------------------------------------------------------
    # Map produced signal → generating node
    # --------------------------------------------------------

    producer = {
        item["output"]: item["node"]
        for item in operations
    }

    # --------------------------------------------------------
    # Create data-flow edges
    # --------------------------------------------------------

    for item in operations:

        destination_node = item["node"]

        for index, signal in enumerate(item["inputs"]):

            # ----------------------------------------------
            # Signal comes from another operation
            # ----------------------------------------------

            if signal in producer:

                source_node = producer[signal]

                lines.append(
                    f'    {source_node} -> {destination_node} '
                    f'[xlabel="{signal}"];'
                )

            # ----------------------------------------------
            # Signal is a primary input
            # ----------------------------------------------

            else:

                safe_name = re.sub(
                    r"[^A-Za-z0-9_]",
                    "_",
                    signal
                )

                lines.append(
                    f'    IN_{safe_name} -> {destination_node};'
                )

    lines.append("")

    # --------------------------------------------------------
    # Connect final outputs
    # --------------------------------------------------------

    for signal in final_outputs:

        if signal not in producer:
            continue

        source_node = producer[signal]

        safe_name = re.sub(
            r"[^A-Za-z0-9_]",
            "_",
            signal
        )

        lines.append(
            f'    {source_node} -> OUT_{safe_name};'
        )

    lines.append("")

    # --------------------------------------------------------
    # Close graph
    # --------------------------------------------------------

    lines.append("}")

    with open(dot_file, "w") as file:

        file.write(
            "\n".join(lines)
        )


# ============================================================
# GENERATE PNG / SVG
# ============================================================

def generate_images(dot_file, output_directory):

    png_file = os.path.join(
        output_directory,
        "dfg_auto.png"
    )

    svg_file = os.path.join(
        output_directory,
        "dfg_auto.svg"
    )

    # --------------------------------------------------------
    # PNG
    # --------------------------------------------------------

    # Render to stdout and let Python write the output files.
    # This avoids Graphviz output-path issues on WSL / Windows-mounted
    # project directories, especially paths containing spaces.
    png_result = subprocess.run(
        ["dot", "-Tpng", dot_file],
        check=True,
        stdout=subprocess.PIPE,
    )
    with open(png_file, "wb") as image_file:
        image_file.write(png_result.stdout)

    # --------------------------------------------------------
    # SVG
    # --------------------------------------------------------

    svg_result = subprocess.run(
        ["dot", "-Tsvg", dot_file],
        check=True,
        stdout=subprocess.PIPE,
    )
    with open(svg_file, "wb") as image_file:
        image_file.write(svg_result.stdout)

    return png_file, svg_file


# ============================================================
# MAIN
# ============================================================

def main():

    # --------------------------------------------------------
    # Check command-line argument
    # --------------------------------------------------------

    if len(sys.argv) != 2:

        print()
        print(
            "Usage:"
        )
        print(
            "  python3 visualizer.py input/example.dfg"
        )
        print()

        sys.exit(1)

    dfg_file = sys.argv[1]

    # --------------------------------------------------------
    # Check DFG file
    # --------------------------------------------------------

    if not os.path.isfile(dfg_file):

        print()
        print(
            f"ERROR: DFG file not found:"
        )
        print(
            f"  {dfg_file}"
        )
        print()

        sys.exit(1)

    # --------------------------------------------------------
    # Create docs directory
    # --------------------------------------------------------

    docs_directory = "docs"

    os.makedirs(
        docs_directory,
        exist_ok=True
    )

    # --------------------------------------------------------
    # Parse DFG
    # --------------------------------------------------------

    operations, primary_inputs, declared_outputs = parse_dfg(
        dfg_file
    )

    # --------------------------------------------------------
    # Validate
    # --------------------------------------------------------

    if not operations:

        print()
        print(
            "ERROR: No DFG operations found."
        )
        print()
        print(
            "Expected format:"
        )
        print(
            "  NODE: N1 ADD a b x1"
        )
        print(
            "  NODE: N2 MUL x1 x2 x3"
        )
        print()

        sys.exit(1)

    # --------------------------------------------------------
    # Generate DOT
    # --------------------------------------------------------

    dot_file = os.path.join(
        docs_directory,
        "dfg_auto.dot"
    )

    generate_dot(
        operations,
        primary_inputs,
        declared_outputs,
        dot_file
    )

    # --------------------------------------------------------
    # Generate images
    # --------------------------------------------------------

    png_file, svg_file = generate_images(
        dot_file,
        docs_directory
    )

    # --------------------------------------------------------
    # Print summary
    # --------------------------------------------------------

    print()
    print("==============================================")
    print("          DFG VISUALIZATION")
    print("==============================================")
    print()
    print(f"Input file : {dfg_file}")
    print()
    print(f"Operations : {len(operations)}")
    print(
        f"Inputs     : {', '.join(primary_inputs)}"
    )
    print(
        f"Outputs    : {', '.join(declared_outputs)}"
    )
    print()
    print(f"DOT file   : {dot_file}")
    print(f"PNG file   : {png_file}")
    print(f"SVG file   : {svg_file}")
    print()
    print("==============================================")


# ============================================================
# PROGRAM ENTRY POINT
# ============================================================

# ============================================================
# LIVE COMPILER VISUALIZATION
# ============================================================

def _dot_escape(value):
    return str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


def _render_graph(name, title, body, output_dir):
    """Write DOT, SVG and PNG for one graph. Raises on Graphviz failure."""
    os.makedirs(output_dir, exist_ok=True)
    dot_path = os.path.join(output_dir, f"{name}.dot")
    svg_path = os.path.join(output_dir, f"{name}.svg")
    png_path = os.path.join(output_dir, f"{name}.png")
    source = [
        'digraph G {',
        '  graph [rankdir=LR, bgcolor="white", pad="0.25", nodesep="0.45", ranksep="0.7", fontname="Arial", labelloc="t", fontsize=20, label="' + _dot_escape(title) + '"];',
        '  node [fontname="Arial", fontsize=10, style="rounded,filled", penwidth=1.2];',
        '  edge [fontname="Arial", fontsize=9, arrowsize=0.7];',
        *body,
        '}',
    ]
    with open(dot_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(source) + '\n')
    # Capture renderer output and write it with Python. Do not pass an
    # output filename to Graphviz: this is more robust on WSL mounted drives.
    svg_result = subprocess.run(
        ['dot', '-Tsvg', dot_path],
        check=True,
        stdout=subprocess.PIPE,
    )
    with open(svg_path, 'wb') as f:
        f.write(svg_result.stdout)

    png_result = subprocess.run(
        ['dot', '-Tpng', dot_path],
        check=True,
        stdout=subprocess.PIPE,
    )
    with open(png_path, 'wb') as f:
        f.write(png_result.stdout)

    return dot_path, svg_path, png_path


def generate_compiler_visualizations(dfg, schedule, scheduled, fu_binding,
                                     live_ranges, registers, datapath,
                                     output_directory):
    """Generate diagrams directly from the live compiler data structures.

    No DFG reparsing or independent scheduling/binding is performed here.
    Returns a mapping from visualization name to generated artifact paths.
    """
    os.makedirs(output_directory, exist_ok=True)
    outputs = {}
    producer = {node.output: node for node in dfg.nodes}

    # 1. DFG from the already parsed DFG object.
    body = []
    for signal in dfg.inputs:
        body.append(f'  "in_{_dot_escape(signal)}" [shape=ellipse, fillcolor="#f7f7f7", label="{_dot_escape(signal)}"];')
    for node in dfg.nodes:
        color = {'ADD':'#cfe8ff','SUB':'#cfe8ff','MUL':'#d9f2d9','DIV':'#fff0bf'}.get(node.operation, '#eeeeee')
        body.append(f'  "{_dot_escape(node.node_id)}" [shape=box, fillcolor="{color}", label="{_dot_escape(node.node_id)}\\n{_dot_escape(node.operation)}\\n{_dot_escape(node.output)}"];')
        for signal in node.inputs:
            if signal in producer:
                src = producer[signal].node_id
            else:
                src = f'in_{signal}'
            body.append(f'  "{_dot_escape(src)}" -> "{_dot_escape(node.node_id)}" [label="{_dot_escape(signal)}"];')
    for signal in dfg.outputs:
        out_id = f'out_{signal}'
        body.append(f'  "{_dot_escape(out_id)}" [shape=doublecircle, fillcolor="#d9f2f2", label="{_dot_escape(signal)}"];')
        if signal in producer:
            body.append(f'  "{_dot_escape(producer[signal].node_id)}" -> "{_dot_escape(out_id)}";')
    outputs['dfg'] = _render_graph('dfg', 'Data Flow Graph', body, output_directory)

    # 2. Actual list schedule. Edges are annotated with scheduled start cycles.
    body = []
    for cycle in sorted(schedule):
        for node in schedule[cycle]:
            body.append(f'  "{_dot_escape(node.node_id)}" [shape=box, fillcolor="#e7efff", label="{_dot_escape(node.node_id)}\\n{_dot_escape(node.operation)}\\nCycle {cycle}"];')
    for node in dfg.nodes:
        for pred in node.predecessors:
            body.append(f'  "{_dot_escape(pred.node_id)}" -> "{_dot_escape(node.node_id)}";')
    outputs['scheduled_dfg'] = _render_graph('scheduled_dfg', 'Resource-Constrained Schedule', body, output_directory)

    # 3. Actual functional-unit assignment, grouped by physical FU.
    body = []
    for fu in sorted(set(fu_binding.values())):
        fu_id = f'fu_{fu}'
        body.append(f'  "{_dot_escape(fu_id)}" [shape=component, fillcolor="#fff0bf", label="{_dot_escape(fu)}"];')
        assigned = sorted((scheduled[nid], nid) for nid, assigned_fu in fu_binding.items() if assigned_fu == fu)
        for cycle, node_id in assigned:
            op = dfg.get_node(node_id).operation
            task_id = f'{fu}_{node_id}'
            body.append(f'  "{_dot_escape(task_id)}" [shape=box, fillcolor="#e9f5e9", label="{_dot_escape(node_id)}\\n{_dot_escape(op)}\\nCycle {cycle}"];')
            body.append(f'  "{_dot_escape(fu_id)}" -> "{_dot_escape(task_id)}";')
    outputs['fu_binding'] = _render_graph('fu_binding', 'Functional Unit Binding', body, output_directory)

    # 4. Actual register allocation and live intervals.
    body = []
    for reg in sorted(set(registers.values())):
        rid = f'reg_{reg}'
        body.append(f'  "{_dot_escape(rid)}" [shape=component, fillcolor="#e7efff", label="{_dot_escape(reg)}"];')
        vars_for_reg = sorted(v for v, r in registers.items() if r == reg)
        for var in vars_for_reg:
            start, end = live_ranges[var]
            var_id = f'{reg}_{var}'
            body.append(f'  "{_dot_escape(var_id)}" [shape=box, fillcolor="#f1e8ff", label="{_dot_escape(var)}\\n[{start}, {end})"];')
            body.append(f'  "{_dot_escape(rid)}" -> "{_dot_escape(var_id)}";')
    outputs['register_binding'] = _render_graph('register_binding', 'Register Allocation and Live Ranges', body, output_directory)

    # 5. Datapath generated from the actual datapath dictionary.
    body = []
    for signal in datapath['inputs']:
        body.append(f'  "{_dot_escape(signal)}" [shape=ellipse, fillcolor="#f7f7f7"];')
    for reg in datapath['registers']:
        body.append(f'  "{_dot_escape(reg)}" [shape=cylinder, fillcolor="#e7efff"];')
    for fu in datapath['functional_units']:
        body.append(f'  "{_dot_escape(fu)}" [shape=component, fillcolor="#fff0bf"];')
    for op in datapath['operations']:
        fu, node_id = op['functional_unit'], op['node']
        for signal in op['inputs']:
            if signal in registers:
                src = registers[signal]
            elif signal in datapath['outputs']:
                src = f'out_{signal}'      # output register read back as an operand
            else:
                src = signal
            body.append(f'  "{_dot_escape(src)}" -> "{_dot_escape(fu)}" [label="{_dot_escape(signal)}"];')
        dest = op['destination_register']
        dest_id = dest if dest != 'OUTPUT' else f'out_{op["output"]}'
        if dest == 'OUTPUT':
            body.append(f'  "{_dot_escape(dest_id)}" [shape=doublecircle, fillcolor="#d9f2f2", label="{_dot_escape(op["output"])}"];')
        body.append(f'  "{_dot_escape(fu)}" -> "{_dot_escape(dest_id)}" [label="{_dot_escape(node_id)} / C{op["cycle"]}"];')
    outputs['datapath_architecture'] = _render_graph('datapath_architecture', 'Bound Datapath Architecture', body, output_directory)

    # Compatibility copies (older README links use these names). Copying is
    # best-effort: on WSL /mnt/c a file that is open in a Windows viewer
    # (VS Code preview, Photos, ...) cannot be overwritten and raises
    # Errno 22, which must not abort the diagrams that were already drawn.
    def _copy_artifact_bytes(source_path, destination_path):
        with open(source_path, 'rb') as source_file:
            content = source_file.read()
        with open(destination_path, 'wb') as destination_file:
            destination_file.write(content)

    def _sync_aliases(source_name, alias_name):
        paths = []
        for ext in ('dot', 'svg', 'png'):
            src = os.path.join(output_directory, f'{source_name}.{ext}')
            dst = os.path.join(output_directory, f'{alias_name}.{ext}')
            try:
                _copy_artifact_bytes(src, dst)
            except OSError as error:
                print(f"WARNING: could not update {dst}: {error}\n"
                      f"         (close it in any image viewer/preview and re-run)")
            paths.append(dst)
        return tuple(paths)

    outputs['dfg_auto'] = _sync_aliases('dfg', 'dfg_auto')
    outputs['bound_datapath'] = _sync_aliases('datapath_architecture',
                                              'bound_datapath')
    return outputs


if __name__ == "__main__":
    main()