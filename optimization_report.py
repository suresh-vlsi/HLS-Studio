import re
import streamlit as st


def render_optimization_report():

    st.markdown("""
    <div class="panel">
      <div class="kicker">DIEHARD / COMPILER OPTIMIZATION</div>
      <h2 style="color:#f4f8ff">Optimization Report</h2>
      <p style="color:#a9bdd4">
      Analyze dead-code elimination, scheduling improvements,
      synthesis results and verification status.
      </p>
    </div>
    """, unsafe_allow_html=True)

    stages = st.session_state.get("silicon_stages", [])
    hls = next(
        (x for x in stages if x["stage"] == "HLS compilation"),
        None
    )

    if not hls:
        st.info("Run Silicon Analysis first to generate optimization data.")
        return

    log = hls.get("log", "")

    def extract(pattern, default=None):
        match = re.search(pattern, log, re.I)
        return int(match.group(1)) if match else default

    before = extract(r"Operations before optimization\s*:\s*(\d+)")
    removed = extract(r"Operations removed\s*:\s*(\d+)")
    after = extract(r"Operations after optimization\s*:\s*(\d+)")

    latency_match = re.search(
        r"Constrained schedule latency:\s*(\d+)\s*cycles",
        log,
        re.I
    )
    optimized_latency = (
        int(latency_match.group(1)) if latency_match else None
    )

    cells = st.session_state.get("silicon_cells")
    pipeline_ok = st.session_state.get("silicon_ok", False)

    if before is None or removed is None or after is None:
        st.warning(
            "DCE statistics were not found in the latest HLS log. "
            "Run the updated HLS compiler through Silicon Analysis."
        )
        return

    st.subheader("Dead Code Elimination")

    c1, c2, c3 = st.columns(3)
    c1.metric("Before optimization", before)
    c2.metric("Operations removed", removed, delta=f"-{removed}")
    c3.metric("After optimization", after)

    reduction = (removed / before * 100) if before else 0

    st.progress(min(reduction / 100, 1.0))
    st.caption(f"Operation-count reduction: {reduction:.2f}%")

    st.divider()
    st.subheader("Baseline comparison")

    st.caption(
        "Enter the measurements from your unoptimized run. "
        "The defaults are your previously measured extended-DFG results."
    )

    b1, b2 = st.columns(2)

    with b1:
        baseline_latency = st.number_input(
            "Baseline constrained latency (cycles)",
            min_value=1, max_value=100000,
            value=9, key="opt_baseline_latency"
        )

    with b2:
        baseline_cells = st.number_input(
            "Baseline generic logic cells",
            min_value=1, max_value=100000000,
            value=1441, key="opt_baseline_cells"
        )

    st.subheader("Scheduling and synthesis")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Optimized latency",
        f"{optimized_latency} cycles" if optimized_latency is not None else "N/A"
    )

    c2.metric(
        "Optimized generic cells",
        cells if cells is not None else "N/A"
    )

    c3.metric(
        "Verification pipeline",
        f"{sum(x['status'] == 'PASS' for x in stages)}/{len(stages)}"
    )

    if optimized_latency is not None:
        saved = baseline_latency - optimized_latency
        latency_pct = saved / baseline_latency * 100

        c1, c2 = st.columns(2)
        c1.metric("Cycles saved", saved, delta=f"{latency_pct:.2f}%")

    if cells is not None:
        saved_cells = baseline_cells - cells
        cell_pct = saved_cells / baseline_cells * 100

        c2.metric(
            "Generic cells saved",
            saved_cells,
            delta=f"{cell_pct:.2f}%"
        )

    if pipeline_ok:
        st.success("RTL synthesis and verification pipeline passed.")
    else:
        st.error("The latest Silicon Analysis pipeline did not fully pass.")

    report = [
        "DIEHARD HLS STUDIO - OPTIMIZATION REPORT",
        "=" * 48,
        f"Operations before optimization: {before}",
        f"Operations removed: {removed}",
        f"Operations after optimization: {after}",
        f"Operation reduction: {reduction:.2f}%",
        f"Baseline latency: {baseline_latency} cycles",
        f"Optimized latency: {optimized_latency}",
        f"Baseline generic cells: {baseline_cells}",
        f"Optimized generic cells: {cells}",
        f"Verification passed: {pipeline_ok}",
        "",
        "Optimization pass: Dead Code Elimination",
        "Note: Generic logic cell count is not physical silicon area."
    ]

    st.download_button(
        "Download Optimization Report",
        data="\n".join(report),
        file_name="diehard_optimization_report.txt",
        mime="text/plain",
        use_container_width=True
    )
