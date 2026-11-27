from pathlib import Path
import re
import sys
import streamlit as st


def render_silicon_analysis(source, ROOT, OUT, run_cmd, artifact_download):

    sim_dir = OUT / "simulation"
    sim_dir.mkdir(parents=True, exist_ok=True)

    rtl = OUT / "datapath.v"
    tb = ROOT / "tb" / "tb_datapath.sv"

    synth_rtl = sim_dir / "synthesized_datapath.v"
    synth_tb = sim_dir / "tb_synth_datapath.sv"
    synth_vvp = sim_dir / "synth_sim.vvp"

    st.markdown("""
    <div class="panel">
      <div class="kicker">DIEHARD / SILICON ANALYSIS</div>
      <h2 style="color:#f4f8ff">RTL Synthesis & Verification</h2>
      <p style="color:#a9bdd4">
      Complete HLS compilation, RTL simulation, Yosys synthesis
      and post-synthesis netlist verification.
      </p>
    </div>
    """, unsafe_allow_html=True)

    width = st.number_input(
        "Data width (bits)", 1, 256, 16,
        key="silicon_width"
    )

    c1, c2, c3, c4 = st.columns(4)

    with c1:
        add = st.number_input("ADD units", 1, 32, 1,
                              key="silicon_add")
    with c2:
        sub = st.number_input("SUB units", 1, 32, 1,
                              key="silicon_sub")
    with c3:
        mul = st.number_input("MUL units", 1, 32, 1,
                              key="silicon_mul")
    with c4:
        div = st.number_input("DIV units", 1, 32, 1,
                              key="silicon_div")

    resources = f"ADD={add},SUB={sub},MUL={mul},DIV={div}"

    if st.button(
        "▶ RUN COMPLETE HLS FLOW",
        type="primary",
        use_container_width=True
    ):

        stages = []

        def record(name, code, log, passed=None):
            if passed is None:
                passed = code == 0
            stages.append({
                "stage": name,
                "status": "PASS" if passed else "FAIL",
                "log": log
            })
            return passed

        # 1. HLS compilation

        with st.spinner("Stage 1: Running HLS compiler..."):

            code, log = run_cmd([
                sys.executable,
                "main.py",
                str(source.relative_to(ROOT)),
                "--width", str(width),
                "--resources", resources
            ], timeout=600)

        if not record("HLS compilation", code, log):
            st.session_state["silicon_stages"] = stages
            st.error("HLS compilation failed.")
            st.stop()

        # 2. Identify generated RTL

        if not rtl.exists() or not tb.exists():
            record("RTL generation", 1, "RTL or testbench missing.")
            st.session_state["silicon_stages"] = stages
            st.stop()

        rtl_text = rtl.read_text(errors="replace")

        match = re.search(r"\bmodule\s+(\w+)", rtl_text)

        if not match:
            record("RTL module detection", 1, "Top module not found.")
            st.session_state["silicon_stages"] = stages
            st.stop()

        top = match.group(1)

        # 3. Original RTL simulation

        with st.spinner("Stage 2: Running RTL simulation..."):

            code1, log1 = run_cmd([
                "iverilog", "-g2012",
                "-o", str(sim_dir / "rtl_sim.vvp"),
                str(rtl), str(tb)
            ], timeout=300)

            if code1 == 0:
                code2, log2 = run_cmd(
                    ["vvp", str(sim_dir / "rtl_sim.vvp")],
                    timeout=300
                )
            else:
                code2, log2 = code1, ""

        rtl_log = log1 + "\n" + log2

        rtl_pass = (
            code1 == 0
            and code2 == 0
            and "RESULT: PASS" in rtl_log
            and "0 errors" in rtl_log
        )

        if not record("RTL simulation", code2, rtl_log, rtl_pass):
            st.session_state["silicon_stages"] = stages
            st.error("Original RTL simulation failed.")
            st.stop()

        # 4. Yosys generic synthesis

        yosys_script = (
            f'read_verilog -sv "{rtl}"; '
            f'hierarchy -check -top {top}; '
            f'synth -top {top}; '
            f'stat; '
            f'write_verilog -noattr "{synth_rtl}"'
        )

        with st.spinner("Stage 3: Running Yosys synthesis..."):

            code, yosys_log = run_cmd(
                ["yosys", "-p", yosys_script],
                timeout=900
            )

        yosys_pass = code == 0 and synth_rtl.exists()

        if not record("Yosys synthesis", code, yosys_log, yosys_pass):
            st.session_state["silicon_stages"] = stages
            st.error("Yosys synthesis failed.")
            st.stop()

        # 5. Generate compatible synthesized testbench

        tb_text = tb.read_text(errors="replace")

        pattern = (
            rf"\b{re.escape(top)}\s*#\s*"
            r"\(\s*\.WIDTH\s*\(\s*WIDTH\s*\)\s*\)"
            r"\s*dut\b"
        )

        tb_text, replacements = re.subn(
            pattern, f"{top} dut", tb_text
        )

        if replacements == 0:
            record(
                "Testbench adaptation", 1,
                "Could not locate parameterized DUT instance."
            )
            st.session_state["silicon_stages"] = stages
            st.stop()

        tb_text = tb_text.replace(
            "output/datapath.vcd",
            "output/simulation/synthesized_datapath.vcd"
        )

        synth_tb.write_text(tb_text)

        # 6. Compile synthesized netlist

        simcells = Path("/usr/share/yosys/simcells.v")

        if not simcells.exists():
            record(
                "Netlist simulation compilation", 1,
                "Yosys simcells.v not found."
            )
            st.session_state["silicon_stages"] = stages
            st.stop()

        with st.spinner("Stage 4: Compiling synthesized netlist..."):

            code1, log1 = run_cmd([
                "iverilog", "-g2012",
                "-o", str(synth_vvp),
                str(simcells),
                str(synth_rtl),
                str(synth_tb)
            ], timeout=300)

        if not record(
            "Netlist compilation", code1, log1
        ):
            st.session_state["silicon_stages"] = stages
            st.stop()

        # 7. Run synthesized netlist simulation

        with st.spinner("Stage 5: Verifying synthesized netlist..."):

            code2, log2 = run_cmd(
                ["vvp", str(synth_vvp)],
                timeout=300
            )

        synth_log = log2

        synth_pass = (
            code2 == 0
            and "RESULT: PASS" in synth_log
            and "0 errors" in synth_log
        )

        record(
            "Synthesized netlist simulation",
            code2,
            synth_log,
            synth_pass
        )

        # 8. Save execution results

        cell_match = re.search(
            r"Number of cells:\s+(\d+)",
            yosys_log
        )

        cells = int(cell_match.group(1)) if cell_match else None

        st.session_state["silicon_stages"] = stages
        st.session_state["silicon_cells"] = cells
        st.session_state["silicon_top"] = top

        st.session_state["silicon_ok"] = all(
            x["status"] == "PASS" for x in stages
        )

    # Results dashboard

    if "silicon_stages" in st.session_state:

        stages = st.session_state["silicon_stages"]

        st.divider()
        st.subheader("Execution results")

        passed = sum(x["status"] == "PASS" for x in stages)

        m1, m2, m3 = st.columns(3)

        m1.metric("Stages passed", f"{passed}/{len(stages)}")
        m2.metric(
            "Generic logic cells",
            st.session_state.get("silicon_cells") or "N/A"
        )
        m3.metric(
            "Top module",
            st.session_state.get("silicon_top", "N/A")
        )

        if st.session_state.get("silicon_ok"):
            st.success("COMPLETE HLS FLOW PASSED")
        else:
            st.error("One or more execution stages failed.")

        for item in stages:

            with st.expander(
                f"{item['status']} — {item['stage']}",
                expanded=item["status"] == "FAIL"
            ):
                st.code(item["log"][-20000:], language="text")

        st.subheader("Generated artifacts")

        for path in [
            rtl,
            synth_rtl,
            tb,
            synth_tb,
            OUT / "datapath.vcd",
            sim_dir / "synthesized_datapath.vcd",
            sim_dir / "rtl_sim.vvp",
            synth_vvp
        ]:
            if path.exists():
                artifact_download(
                    path, "Download " + path.name
                )
