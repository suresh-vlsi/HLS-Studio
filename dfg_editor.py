from pathlib import Path
import json
import re
import streamlit as st

from dfg import parse_dfg, DFGError


def load_graph(path):
    dfg = parse_dfg(path)

    return {
        "inputs": list(dfg.inputs),
        "nodes": [
            {
                "id": n.node_id,
                "op": n.operation,
                "a": n.inputs[0],
                "b": n.inputs[1],
                "out": n.output
            }
            for n in dfg.nodes
        ],
        "outputs": list(dfg.outputs)
    }


def graph_text(inputs, nodes, outputs):
    lines = [
        "INPUTS: " + ",".join(inputs),
        ""
    ]

    for n in nodes:
        lines.append(
            f"NODE: {n['id']} {n['op']} "
            f"{n['a']} {n['b']} {n['out']}"
        )

    lines.extend(["", "OUTPUTS: " + ",".join(outputs)])

    return "\n".join(lines) + "\n"


def graph_dot(inputs, nodes, outputs):
    lines = [
        "digraph DFG {",
        'rankdir=LR;',
        'bgcolor="transparent";',
        'node [fontname="Arial", fontcolor="#EAF2FF", '
        'color="#42658D", style="filled", penwidth=1.5];',
        'edge [color="#55A6E8", fontcolor="#A9C8E8", '
        'fontcolor="#A9C8E8", arrowsize=0.8];',
        'graph [pad="0.3", nodesep="0.45", ranksep="0.8"];'
    ]

    producer = {}

    for i, name in enumerate(inputs):
        key = f"src_{i}"
        producer[name] = key
        lines.append(
            f'{key} [shape=ellipse, fillcolor="#173B56", '
            f'label={json.dumps(name)}];'
        )

    for n in nodes:
        key = "op_" + n["id"]
        label = (
            f'{n["id"]}\\n{n["op"]}\\n'
            f'{n["a"]}, {n["b"]}\\n→ {n["out"]}'
        )

        lines.append(
            f'{key} [shape=box, style="rounded,filled", '
            f'fillcolor="#142A45", color="#3285D5", '
            f'label={json.dumps(label)}];'
        )

        for operand, port in [(n["a"], "A"), (n["b"], "B")]:
            if operand in producer:
                lines.append(
                    f'{producer[operand]} -> {key} '
                    f'[label="{port}"];'
                )

        producer[n["out"]] = key

    for i, name in enumerate(outputs):
        key = f"out_{i}"
        lines.append(
            f'{key} [shape=doublecircle, fillcolor="#124B3B", '
            f'color="#39C58A", label={json.dumps(name)}];'
        )

        if name in producer:
            lines.append(f'{producer[name]} -> {key};')

    lines.append("}")
    return "\n".join(lines)


def render_dfg_editor(ROOT, OUT):

    st.markdown("""
    <div class="panel">
      <div class="kicker">DIEHARD / GRAPH DESIGN ENVIRONMENT</div>
      <h2>Interactive DFG Designer</h2>
      <p style="color:#a9bdd4">
      Construct arithmetic dataflow graphs and send validated
      designs directly to the existing HLS compiler.
      </p>
    </div>
    """, unsafe_allow_html=True)

    if "designer_nodes" not in st.session_state:

        example = ROOT / "input" / "example.dfg"
        initial = load_graph(example)

        st.session_state["designer_inputs"] = initial["inputs"]
        st.session_state["designer_nodes"] = initial["nodes"]
        st.session_state["designer_outputs"] = initial["outputs"]

    inputs = st.session_state["designer_inputs"]
    nodes = st.session_state["designer_nodes"]

    # --------------------------------------------------
    # Input configuration
    # --------------------------------------------------

    st.subheader("01 / Primary inputs")

    input_text = st.text_input(
        "Comma-separated input signals",
        value=",".join(inputs),
        key="designer_input_text"
    )

    if st.button("Update primary inputs"):
        updated = [x.strip() for x in input_text.split(",") if x.strip()]
        st.session_state["designer_inputs"] = updated
        st.rerun()

    inputs = st.session_state["designer_inputs"]
    nodes = st.session_state["designer_nodes"]

    # --------------------------------------------------
    # Available variables
    # --------------------------------------------------

    available = inputs + [n["out"] for n in nodes]

    st.divider()
    st.subheader("02 / Operation palette")

    with st.form("add_dfg_operation"):

        op = st.selectbox(
            "Operation",
            ["ADD", "SUB", "MUL", "DIV"]
        )

        col1, col2 = st.columns(2)

        with col1:
            operand_a = st.selectbox(
                "Operand A",
                available,
                key="designer_operand_a"
            )

        with col2:
            operand_b = st.selectbox(
                "Operand B",
                available,
                key="designer_operand_b"
            )

        add_node = st.form_submit_button(
            "＋ Add operation",
            use_container_width=True
        )

        if add_node:

            next_id = max(
                [
                    int(m.group(1))
                    for n in nodes
                    if (m := re.fullmatch(r"N(\d+)", n["id"]))
                ],
                default=0
            ) + 1

            used = {n["out"] for n in nodes}

            output_name = f"v{next_id}"

            while output_name in used or output_name in inputs:
                next_id += 1
                output_name = f"v{next_id}"

            nodes.append({
                "id": f"N{next_id}",
                "op": op,
                "a": operand_a,
                "b": operand_b,
                "out": output_name
            })

            st.session_state["designer_nodes"] = nodes
            st.rerun()

    # --------------------------------------------------
    # Remove operation
    # --------------------------------------------------

    if nodes:

        st.subheader("03 / Edit operations")

        node_ids = [n["id"] for n in nodes]

        with st.form("remove_dfg_operation"):

            selected = st.selectbox(
                "Select operation to remove",
                node_ids
            )

            remove = st.form_submit_button(
                "Remove selected operation"
            )

            if remove:
                st.session_state["designer_nodes"] = [
                    n for n in nodes if n["id"] != selected
                ]
                st.rerun()

    # --------------------------------------------------
    # Output configuration
    # --------------------------------------------------

    nodes = st.session_state["designer_nodes"]
    available = inputs + [n["out"] for n in nodes]

    st.divider()
    st.subheader("04 / Primary outputs")

    current_outputs = [
        x for x in st.session_state.get("designer_outputs", [])
        if x in available
    ]

    outputs = st.multiselect(
        "Select output signals",
        available,
        default=current_outputs,
        key="designer_output_selection"
    )

    st.session_state["designer_outputs"] = outputs

    # --------------------------------------------------
    # Live graph
    # --------------------------------------------------

    st.divider()
    st.subheader("05 / Graph visualization")

    c1, c2, c3 = st.columns(3)

    c1.metric("Operations", len(nodes))
    c2.metric("Primary inputs", len(inputs))
    c3.metric("Primary outputs", len(outputs))

    if nodes:
        st.graphviz_chart(
            graph_dot(inputs, nodes, outputs),
            use_container_width=True
        )
    else:
        st.info("Add operations to construct your DFG.")

    # --------------------------------------------------
    # Validation using original parser
    # --------------------------------------------------

    st.divider()
    st.subheader("06 / Validate and export")

    content = graph_text(inputs, nodes, outputs)

    if st.button(
        "✓ VALIDATE DFG",
        type="primary",
        use_container_width=True
    ):

        validation_path = OUT / "_designer_validation.dfg"
        validation_path.parent.mkdir(parents=True, exist_ok=True)
        validation_path.write_text(content)

        try:
            parsed = parse_dfg(validation_path)

            st.session_state["designer_valid"] = True
            st.session_state["designer_validation_message"] = (
                f"Valid DFG: {len(parsed.nodes)} operations, "
                f"{len(parsed.inputs)} inputs, "
                f"{len(parsed.outputs)} outputs."
            )

        except (DFGError, ValueError) as exc:

            st.session_state["designer_valid"] = False
            st.session_state["designer_validation_message"] = str(exc)

        finally:
            validation_path.unlink(missing_ok=True)

    if "designer_validation_message" in st.session_state:

        if st.session_state["designer_valid"]:
            st.success(st.session_state["designer_validation_message"])
        else:
            st.error(st.session_state["designer_validation_message"])

    # --------------------------------------------------
    # Export
    # --------------------------------------------------

    valid = False

    export_path = ROOT / "input" / "designer_generated.dfg"

    if st.session_state.get("designer_valid"):

        try:
            OUT.mkdir(parents=True, exist_ok=True)
            validation_path = OUT / "_designer_export_check.dfg"
            validation_path.write_text(content)
            parse_dfg(validation_path)
            validation_path.unlink(missing_ok=True)
            valid = True
        except Exception:
            valid = False
            validation_path.unlink(missing_ok=True)

    if valid:

        st.download_button(
            "↓ Download compiler-compatible DFG",
            data=content,
            file_name="designer_generated.dfg",
            mime="text/plain",
            use_container_width=True
        )

        if st.button("Save DFG to HLS project", use_container_width=True):

            export_path.parent.mkdir(parents=True, exist_ok=True)
            export_path.write_text(content)

            st.success(
                f"Saved successfully: {export_path}"
            )

    st.caption(
        "Validation is performed using your original dfg.py parser. "
        "The compiler's DFG format remains unchanged."
    )

    # --------------------------------------------------
    # Reset
    # --------------------------------------------------

    st.divider()

    if st.button("Reset to original example.dfg"):

        initial = load_graph(ROOT / "input" / "example.dfg")

        st.session_state["designer_inputs"] = initial["inputs"]
        st.session_state["designer_nodes"] = initial["nodes"]
        st.session_state["designer_outputs"] = initial["outputs"]

        for key in [
            "designer_valid",
            "designer_validation_message",
            "designer_output_selection"
        ]:
            st.session_state.pop(key, None)

        st.rerun()
