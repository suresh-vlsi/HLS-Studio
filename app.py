from __future__ import annotations
import json, os, re, subprocess, sys, time
from pathlib import Path
import pandas as pd
import streamlit as st
from dfg_editor import render_dfg_editor
from silicon_analysis import render_silicon_analysis
from optimization_report import render_optimization_report

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output'
DOCS = ROOT / 'docs'
DSE_DIR = OUT / 'dse'
INPUT_DIR = ROOT / 'input'

st.set_page_config(page_title='DieHard HLS Studio', page_icon='⚡', layout='wide', initial_sidebar_state='expanded')

st.markdown('''<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family: Inter, sans-serif;}
.stApp {background: radial-gradient(ellipse at 12% 0%, #17263b 0%, #0b1220 38%, #080d17 100%); color:#e6edf7;}
[data-testid="stSidebar"] {background:#0b1422;border-right:1px solid #26364b;}
[data-testid="stMetric"] {background:#111e2e;border:1px solid #263b52;padding:16px;border-radius:12px;}
[data-testid="stMetricValue"] {color:#f2f7ff;font-family:'IBM Plex Mono',monospace;}
.stButton>button {background:#1d75d2;color:white;border:1px solid #398de8;border-radius:8px;font-weight:650;}
.stButton>button:hover {background:#2988ed;color:white;border-color:#64a9f2;}
.block-container {padding-top:1.5rem;max-width:1500px;}
.dh-brand {font-size:1.55rem;font-weight:800;letter-spacing:.02em;color:#f5f8ff;}
.dh-sub {color:#8fa7c3;font-family:'IBM Plex Mono',monospace;font-size:.75rem;letter-spacing:.12em;}
.panel {background:linear-gradient(145deg,#132238,#0e1929);border:1px solid #263d56;border-radius:13px;padding:17px 19px;margin-bottom:12px;}
.kicker {color:#7ea9d6;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;}
.mono {font-family:'IBM Plex Mono',monospace;}
[data-testid="stDataFrame"] {border:1px solid #263d56;border-radius:10px;}
hr {border-color:#26364b;}
</style>''', unsafe_allow_html=True)


def run_cmd(args, timeout=1800):
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout + ('\n' + p.stderr if p.stderr else '')


def available(cmd):
    from shutil import which
    return which(cmd) is not None


def load_dfg(path: Path):
    from dfg import parse_dfg
    dfg = parse_dfg(str(path))
    return dfg


def dse_data():
    p = DSE_DIR / 'dse_report.json'
    if p.exists():
        try: return json.loads(p.read_text())
        except Exception: return []
    return []


def artifact_download(path: Path, label: str, mime=None):
    if path.exists() and path.is_file():
        st.download_button(label, path.read_bytes(), file_name=path.name, mime=mime, use_container_width=True)

with st.sidebar:
    st.markdown('<div class="dh-brand">⚡ DIEHARD</div><div class="dh-sub">HIGH-LEVEL SYNTHESIS STUDIO</div>', unsafe_allow_html=True)
    st.markdown('---')
    page = st.radio('WORKSPACE', ['Overview','DFG Explorer', 'DFG Designer','HLS Compiler','Scheduling & Binding','Datapath & RTL','Verification','Silicon Analysis','Optimization Report','Design Space Exploration','Artifacts & Logs'], label_visibility='visible')
    st.markdown('---')
    st.caption('ENGINE STATUS')
    st.markdown(f"🟢 Python {sys.version_info.major}.{sys.version_info.minor}")
    st.markdown(('🟢' if available('iverilog') and available('vvp') else '🟡') + ' Icarus Verilog')
    st.markdown(('🟢' if available('yosys') else '🟡') + ' Yosys')
    st.markdown(('🟢' if available('dot') else '🟡') + ' Graphviz')
    st.caption('DIEHARD HLS · CLOUD WORKSPACE')

st.markdown('<div class="dh-sub">ENGINEERING WORKSPACE / DFG-BASED HLS COMPILER</div>', unsafe_allow_html=True)
st.title(page)
st.caption('Explore, schedule, bind, generate and verify arithmetic dataflow graphs.')

# Select a source design. Uploaded files are stored as project inputs.
known = sorted(INPUT_DIR.glob('*.dfg'))
with st.sidebar:
    st.markdown('### Active design')
    options = [p.name for p in known]
    default_idx = options.index(st.session_state.get('design', options[0])) if st.session_state.get('design', options[0]) in options else 0
    selected = st.selectbox('DFG source', options, index=default_idx)
    st.session_state['design'] = selected
    upload = st.file_uploader('Import DFG', type=['dfg','txt'])
    if upload and st.button('Add to project', use_container_width=True):
        safe = re.sub(r'[^A-Za-z0-9_.-]', '_', upload.name)
        if not safe.lower().endswith('.dfg'): safe += '.dfg'
        (INPUT_DIR / safe).write_bytes(upload.getvalue())
        st.session_state['design'] = safe
        st.success(f'Imported {safe}. Refreshing list on next rerun.')
        st.rerun()

source = INPUT_DIR / st.session_state.get('design', 'example.dfg')
if not source.exists(): source = INPUT_DIR / 'example.dfg'

if page == 'Overview':
    records = dse_data()
    passed = sum(1 for r in records if r.get('status') == 'PASS')
    st.markdown('<div class="panel"><div class="kicker">PROJECT / DIEHARD ASSIGNMENT 02</div><h2 style="margin:.3rem 0;color:#f4f8ff">DFG → Scheduled Datapath → Verilog RTL</h2><p style="color:#a9bdd4;margin:0">A compiler-driven HLS workbench built around the original Python implementation.</p></div>', unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    try:
        d = load_dfg(source)
        c1.metric('DFG operations', len(d.nodes))
        c2.metric('Primary inputs', len(d.inputs))
        c3.metric('Primary outputs', len(d.outputs))
    except Exception as e:
        c1.metric('DFG operations','—'); c2.metric('Primary inputs','—'); c3.metric('Primary outputs','—'); st.error(str(e))
    c4.metric('Recorded DSE passes', f'{passed}/{len(records)}' if records else '—')
    st.subheader('Compiler pipeline')
    stages = [('01','Parse DFG','Dependency graph and topological order'),('02','Schedule','ASAP / ALAP / resource-constrained list scheduling'),('03','Bind','Functional units and physical registers'),('04','Construct','MUX controls, datapath and netlist'),('05','Generate','Verilog RTL and SystemVerilog testbench'),('06','Verify & Explore','Python checks, RTL simulation, Yosys and DSE')]
    cols=st.columns(3)
    for i,(n,t,desc) in enumerate(stages):
        with cols[i%3]: st.markdown(f'<div class="panel"><span class="kicker">STAGE {n}</span><h4 style="margin:.35rem 0;color:#eef5ff">{t}</h4><span style="color:#9db2ca;font-size:.88rem">{desc}</span></div>',unsafe_allow_html=True)
    st.subheader('Quick actions')
    a,b,c=st.columns(3)
    with a:
        if st.button('Open DFG Explorer',use_container_width=True): st.session_state['jump']='DFG Explorer'; st.rerun()
    with b:
        if st.button('Run HLS compiler',use_container_width=True): st.session_state['run_hls']=True; st.session_state['jump']='HLS Compiler'; st.rerun()
    with c:
        if st.button('View DSE results',use_container_width=True): st.session_state['jump']='Design Space Exploration'; st.rerun()

elif page == 'DFG Explorer':
    try:
        d=load_dfg(source)
        left,right=st.columns([1,1])
        with left:
            st.markdown('#### Source definition')
            st.code(source.read_text(),language='text')
            st.markdown('#### Design summary')
            st.write({'Inputs':d.inputs,'Outputs':d.outputs,'Operations':len(d.nodes)})
        with right:
            st.markdown('#### Operation inventory')
            rows=[{'Node':n.node_id,'Operation':n.operation,'Operands':', '.join(n.inputs),'Result':n.output,'Dependencies':', '.join(x.node_id for x in n.predecessors) or '—'} for n in d.nodes]
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            st.markdown('#### Topological order')
            st.code('  →  '.join(n.node_id for n in d.topological_sort()))
        graph=DOCS/'dfg.svg'
        if graph.exists():
            st.markdown('#### Compiler-generated DFG view')
            st.image(str(graph),use_container_width=True)
        else: st.info('Run the HLS compiler to generate a graph for the active design.')
    except Exception as e: st.error(f'DFG parsing failed: {e}')

elif page == 'DFG Designer':
    render_dfg_editor(ROOT, OUT)

elif page == 'HLS Compiler':
    st.markdown('<div class="panel"><div class="kicker">COMPILER CONFIGURATION</div><p style="color:#a9bdd4">Runs the repository’s original <span class="mono">main.py</span> driver. Resource constraints and data width are passed to the existing engine.</p></div>',unsafe_allow_html=True)
    x,y=st.columns(2)
    with x: width=st.number_input('Data width (bits)',min_value=1,max_value=256,value=16)
    with y:
        st.markdown('**Functional-unit limits**')
        r1,r2=st.columns(2)
        add=r1.number_input('ADD',1,32,1); sub=r2.number_input('SUB',1,32,1)
        mul=r1.number_input('MUL',1,32,1); div=r2.number_input('DIV',1,32,1)
    resources=f'ADD={add},SUB={sub},MUL={mul},DIV={div}'
    st.code(f'python main.py "{source.relative_to(ROOT)}" --width {width} --resources "{resources}"')
    if st.button('▶  Execute HLS compilation',type='primary',use_container_width=True):
        with st.spinner('Running DFG analysis, scheduling, binding, verification and RTL generation...'):
            code,log=run_cmd([sys.executable,'main.py',str(source.relative_to(ROOT)),'--width',str(width),'--resources',resources],timeout=600)
        st.session_state['last_hls_log']=log; st.session_state['last_hls_code']=code
        if code==0: st.success('HLS compilation completed successfully.')
        else: st.error(f'HLS compiler exited with status {code}. Inspect the compiler log below.')
    if st.session_state.get('last_hls_log'):
        st.markdown('#### Compiler console')
        st.code(st.session_state['last_hls_log'][-30000:],language='text')
        st.download_button('Download compiler log',st.session_state['last_hls_log'],file_name='diehard_hls_compile.log')

elif page == 'Scheduling & Binding':
    st.markdown('The scheduling and binding tables below are extracted from the compiler’s latest run. Run the HLS Compiler first for the selected DFG.')
    log=st.session_state.get('last_hls_log','')
    if not log: st.info('No interactive compiler run in this session yet.'); st.stop()
    for heading,start,end in [('ASAP schedule','ASAP SCHEDULE','ALAP SCHEDULE'),('ALAP schedule','ALAP SCHEDULE','RESOURCE-CONSTRAINED'),('List schedule','LIST SCHEDULE','FUNCTIONAL UNIT BINDING'),('Functional-unit binding','FUNCTIONAL UNIT BINDING','REGISTER ALLOCATION'),('Register allocation','REGISTER ALLOCATION','DATAPATH GENERATION')]:
        m=re.search(re.escape(start)+r'.*?(?='+re.escape(end)+r')',log,re.I|re.S)
        if m:
            with st.expander(heading,expanded=heading in ('List schedule','Functional-unit binding')): st.code(m.group(0)[-12000:])
    if not any(k in log for k in ['ASAP','ALAP']): st.warning('Could not identify schedule sections in the compiler log.')

elif page == 'Datapath & RTL':
    tabs=st.tabs(['Architecture','Generated RTL','Netlist / MUX','Download artifacts'])
    with tabs[0]:
        found=False
        for name,title in [('datapath_architecture.svg','Datapath architecture'),('fu_binding.svg','Functional-unit binding'),('register_binding.svg','Register binding'),('scheduled_dfg.svg','Scheduled DFG')]:
            p=DOCS/name
            if p.exists(): st.markdown('#### '+title); st.image(str(p),use_container_width=True); found=True
        if not found: st.info('Run HLS compilation to generate compiler-driven architecture views.')
    with tabs[1]:
        p=OUT/'datapath.v'
        if p.exists():
            st.code(p.read_text(errors='replace'),language='verilog')
            artifact_download(p,'Download generated datapath.v','text/plain')
        else: st.info('No RTL generated yet.')
    with tabs[2]:
        for f in ['datapath.v','datapath_example1.v']:
            p=OUT/f
            if p.exists():
                with st.expander(f): st.code(p.read_text(errors='replace')[:30000],language='verilog')
        for f in ['datapath_architecture.dot','fu_binding.dot','register_binding.dot']:
            p=DOCS/f
            if p.exists():
                with st.expander(f): st.code(p.read_text(errors='replace'),language='dot')
    with tabs[3]:
        for p in [OUT/'datapath.v',ROOT/'tb'/'tb_datapath.sv',DOCS/'datapath_architecture.svg',DOCS/'scheduled_dfg.svg']:
            artifact_download(p,'Download '+p.name)

elif page == 'Verification':
    st.markdown('#### RTL simulation')
    rtl=OUT/'datapath.v'; tb=ROOT/'tb'/'tb_datapath.sv'
    if not available('iverilog') or not available('vvp'):
        st.warning('Icarus Verilog is not installed in this runtime. Python model verification still runs as part of main.py; install Icarus to enable RTL simulation.')
    elif not rtl.exists() or not tb.exists(): st.info('Generate RTL and its testbench using the HLS Compiler first.')
    else:
        if st.button('▶ Compile and simulate RTL',type='primary',use_container_width=True):
            with st.spinner('Compiling and running generated SystemVerilog testbench...'):
                code1,log1=run_cmd(['iverilog','-g2012','-Wall','-o',str(OUT/'studio_sim'),str(rtl),str(tb)],timeout=300)
                if code1==0: code2,log2=run_cmd(['vvp',str(OUT/'studio_sim')],timeout=300)
                else: code2,log2=code1,''
            st.session_state['sim_log']=log1+'\n'+log2; st.session_state['sim_ok']=(code1==0 and code2==0)
        if 'sim_log' in st.session_state:
            (st.success if st.session_state.get('sim_ok') else st.error)('RTL simulation passed.' if st.session_state.get('sim_ok') else 'RTL simulation failed.')
            st.code(st.session_state['sim_log'][-20000:])
    st.markdown('#### Existing verification evidence')
    for p in [ROOT/'evidence'/'01_compile.log',ROOT/'evidence'/'02_main.log']:
        if p.exists():
            with st.expander(p.name): st.code(p.read_text(errors='replace')[-12000:])
    st.caption('A successful Python golden-model check is not a substitute for running the generated RTL simulator.')

elif page == 'Silicon Analysis':
    render_silicon_analysis(source, ROOT, OUT, run_cmd, artifact_download)

elif page == 'Optimization Report':
    render_optimization_report()

elif page == 'Design Space Exploration':
    st.markdown('<div class="panel"><div class="kicker">MULTI-OBJECTIVE OPTIMIZATION</div><p style="color:#a9bdd4">The original DSE engine evaluates the configured designs and resource profiles, records latency / register / FU / Yosys metrics, and marks Pareto-optimal points.</p></div>',unsafe_allow_html=True)
    config_path=ROOT/'dse_config.json'
    cfg=json.loads(config_path.read_text())
    st.write(f"**Matrix:** {len(cfg['designs'])} designs × {len(cfg['configurations'])} configurations = {len(cfg['designs'])*len(cfg['configurations'])} experiments")
    with st.expander('Experiment configuration',expanded=False): st.json(cfg)
    if st.button('▶ Run complete DSE matrix',type='primary',use_container_width=True):
        with st.spinner('Running HLS, RTL simulation and Yosys synthesis for each experiment... This may take several minutes.'):
            code,log=run_cmd([sys.executable,'dse.py'],timeout=3600)
        st.session_state['dse_log']=log; st.session_state['dse_code']=code
        if code==0: st.success('DSE matrix completed.');
        else: st.error(f'DSE finished with exit status {code}. Check logs and tool availability.')
    if st.session_state.get('dse_log'):
        with st.expander('DSE execution log'): st.code(st.session_state['dse_log'][-25000:])
    records=dse_data()
    if records:
        df=pd.DataFrame(records)
        st.markdown('#### Experiment results')
        display=[c for c in ['design','configuration','latency','registers','functional_units','yosys_cells','yosys_ff_cells','simulation','yosys_status','status','pareto_optimal'] if c in df]
        st.dataframe(df[display],use_container_width=True,hide_index=True)
        good=df[df.get('status','')=='PASS'] if 'status' in df else df
        if not good.empty:
            l,r=st.columns(2)
            with l: st.markdown('**Latency vs. generic cells**'); st.scatter_chart(good,x='latency',y='yosys_cells',color='design',size='functional_units')
            with r: st.markdown('**Latency vs. HLS registers**'); st.scatter_chart(good,x='latency',y='registers',color='design',size='functional_units')
        artifact_download(DSE_DIR/'dse_report.csv','Download DSE CSV','text/csv')
        artifact_download(DSE_DIR/'dse_report.json','Download DSE JSON','application/json')
    else: st.info('No DSE report found yet. Run the matrix to populate results.')

elif page == 'Artifacts & Logs':
    st.markdown('#### Project evidence and generated artifacts')
    paths=[ROOT/'README.md',ROOT/'RESULTS.md',ROOT/'evidence'/'01_compile.log',ROOT/'evidence'/'02_main.log',ROOT/'evidence'/'03_dse.log',DSE_DIR/'dse_report.csv',DSE_DIR/'dse_report.json']
    for p in paths:
        if p.exists():
            with st.expander(str(p.relative_to(ROOT))):
                if p.suffix=='.json': st.json(json.loads(p.read_text()))
                elif p.suffix=='.csv': st.dataframe(pd.read_csv(p),use_container_width=True)
                else: st.code(p.read_text(errors='replace')[-16000:],language='markdown' if p.suffix=='.md' else 'text')
    st.markdown('#### Download project reports')
    artifact_download(ROOT/'report'/'DFG_Based_HLS_Compiler_Project_Report.pdf','Download project report (PDF)','application/pdf')
    artifact_download(ROOT/'report'/'DFG_Based_HLS_Compiler_Project_Report.docx','Download project report (DOCX)','application/vnd.openxmlformats-officedocument.wordprocessingml.document')

st.markdown('---')
st.caption('DIEHARD HLS STUDIO · UI orchestration around the original assignment engine · Generic synthesis metrics are not physical PPA estimates.')
