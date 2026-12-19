"""Service Restoration Dashboard for the IEEE 33-bus feeder (case33bw).

Put a fault on any line and follow the method:
Graph (BFS dead zone) -> candidate ties -> MILP (LinDistFlow) -> FBS check.

Run:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import streamlit as st

import network33 as net
import plotting
import python_engine as eng
import results_io

HERE = Path(__file__).resolve().parent
CACHE = HERE / "results" / "python"
# MATLAB results written by run_all_faults.m. On your laptop they are in ..\matlab\results; a copy is
# also kept in results\matlab so the online version (GitHub / Streamlit Cloud) can show them too.
MATLAB_DIRS = [HERE.parent / "matlab" / "results", HERE / "results" / "matlab"]
MATLAB_DIR = next((d for d in MATLAB_DIRS if d.exists() and any(d.glob("results_*_*.mat"))), MATLAB_DIRS[-1])
STEPS = ["Base case", "Fault and dead zone", "Candidate ties", "Switching plan", "FBS check and results"]
PLOT_CONFIG = {"displayModeBar": False, "responsive": True}

st.set_page_config(page_title="Service Restoration · IEEE 33-bus", page_icon="⚡", layout="wide",
                   initial_sidebar_state="expanded")

# ---------------------------------------------------------------- styling
st.markdown("""
<style>
/* hide only the menu, Deploy button and footer: the header stays, because it holds the
   ">>" button that opens the sidebar again after it has been closed */
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"], #MainMenu, footer {visibility: hidden;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stExpandSidebarButton"] {visibility: visible !important;}
.block-container {padding-top: 3.5rem; padding-bottom: 2rem; max-width: 1400px;}
h1, h2, h3 {letter-spacing: -0.01em;}
.app-header {display: flex; justify-content: space-between; align-items: flex-end;
  border-bottom: 1px solid #e6e9ef; padding-bottom: 0.9rem; margin-bottom: 1.1rem;}
.app-title {font-size: 1.65rem; font-weight: 700; margin: 0; color: #191919;}
.app-sub {color: #666; font-size: 0.92rem; margin-top: 0.2rem;}
.chip {display: inline-block; padding: 0.28rem 0.75rem; border-radius: 999px; font-size: 0.85rem;
  font-weight: 600; margin-left: 0.4rem; border: 1px solid #e6e9ef; background: #f6f8fa; color: #191919;}
.chip-fault {background: #fdecec; border-color: #f5c2c2; color: #a52627;}
.kpi {border: 1px solid #e6e9ef; border-radius: 12px; padding: 0.85rem 1rem; background: #fff; height: 100%;}
.kpi-label {color: #666; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600;}
.kpi-value {font-size: 1.55rem; font-weight: 700; color: #191919; margin-top: 0.15rem; line-height: 1.2;}
.kpi-unit {font-size: 0.95rem; font-weight: 500; color: #666; margin-left: 0.15rem;}
.kpi-note {color: #666; font-size: 0.82rem; margin-top: 0.2rem;}
.pill {display: inline-block; padding: 0.05rem 0.5rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600;}
.pill-ok {background: #e7f6ea; color: #0b6b1b;}
.pill-bad {background: #fdecec; color: #a52627;}
.pill-warn {background: #fff5dc; color: #7a5200;}
.step-title {font-weight: 700; font-size: 1rem; margin-bottom: 0.3rem;}
.step-num {display: inline-block; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: #257de0;
  color: #fff; text-align: center; line-height: 1.5rem; font-size: 0.8rem; margin-right: 0.45rem;}
.muted {color: #666; font-size: 0.88rem;}
[data-testid="stSidebar"] {border-right: 1px solid #e6e9ef;}
.stTabs [data-baseweb="tab-list"] {gap: 0.25rem;}
.stTabs [data-baseweb="tab"] {padding: 0.5rem 1rem;}
</style>
""", unsafe_allow_html=True)


def fmt_pairs(pairs):
    return ", ".join(f"{a}–{b}" for a, b in pairs) or "—"


def fmt_buses(buses):
    return ", ".join(map(str, buses)) or "—"


def kpi(col, label, value, unit="", note=""):
    col.markdown(f"""<div class="kpi"><div class="kpi-label">{label}</div>
<div class="kpi-value">{value}<span class="kpi-unit">{unit}</span></div>
<div class="kpi-note">{note}</div></div>""", unsafe_allow_html=True)


def step_header(n, title):
    st.markdown(f'<div class="step-title"><span class="step-num">{n}</span>{title}</div>', unsafe_allow_html=True)


ENGINE_FILES = [HERE / "python_engine.py", HERE / "network33.py"]


def results_stamp() -> tuple:
    """File times of the engine and saved results. Passing it to solve() refreshes the cache when a file changes."""
    return tuple(p.stat().st_mtime for p in ENGINE_FILES + sorted(CACHE.glob("results_*_*.mat")))


def saved_results_are_stale() -> bool:
    """True if the engine was edited after precompute_all.py saved the results.

    Compares a fingerprint of the engine files (saved by precompute_all.py in engine_hash.txt),
    not file dates, because git and uploads change file dates.
    """
    saved = CACHE / "engine_hash.txt"
    return saved.exists() and saved.read_text().strip() != results_io.engine_hash(ENGINE_FILES)


@st.cache_data(show_spinner=False)
def _solve(f: int, t: int, whole_bus: bool, stamp: tuple) -> dict:
    path = CACHE / f"results_{f}_{t}.mat"
    if whole_bus and path.exists():
        res = results_io.load_result(path)
        res["candidate_ties"] = eng.candidate_ties((f, t))
        return res
    return eng.restore_fault(f, t, whole_bus=whole_bus)


def solve(f: int, t: int, whole_bus: bool) -> dict:
    """Use the saved result if precompute_all.py made one, otherwise run the engine now."""
    return _solve(f, t, whole_bus, results_stamp())


@st.cache_data(show_spinner=False)
def load_matlab_results(folder: str, stamp: tuple) -> dict:
    """Read every results_f_t.mat that run_all_faults.m saved. `stamp` makes the cache refresh when files change."""
    out = {}
    for path in results_io.list_result_files(folder):
        try:
            m = results_io.load_result(path)
            out[tuple(m["fault"])] = m
        except Exception:
            pass
    return out


def compare_rows(pairs):
    """One row per fault: Python vs MATLAB, with differences (MATLAB - Python)."""
    rows = []
    for (a, b), m in pairs:
        p = solve(a, b, True)
        same_plan = (sorted(map(tuple, p["closed_ties"])) == sorted(map(tuple, m["closed_ties"])) and
                     sorted(map(tuple, p["opened_lines"])) == sorted(map(tuple, m["opened_lines"])) and
                     sorted(p["shed_buses"]) == sorted(m["shed_buses"]))
        dv, dp = m["V_min"] - p["V_min"], m["P_loss"] - p["P_loss"]
        match = same_plan and abs(dv) < 1e-4 and abs(dp) < 0.01 and abs(m["P_served"] - p["P_served"]) < 0.5
        rows.append({"Fault": f"{a}–{b}", "Match": "✅ same" if match else "⚠️ different",
                     "Ties closed (Py)": fmt_pairs(p["closed_ties"]), "Ties closed (MATLAB)": fmt_pairs(m["closed_ties"]),
                     "Lines opened (Py)": fmt_pairs(p["opened_lines"]),
                     "Lines opened (MATLAB)": fmt_pairs(m["opened_lines"]),
                     "P_served Py (kW)": p["P_served"], "P_served MATLAB (kW)": m["P_served"],
                     "V_min Py (p.u.)": p["V_min"], "V_min MATLAB (p.u.)": m["V_min"], "ΔV_min (p.u.)": dv,
                     "P_loss Py (kW)": p["P_loss"], "P_loss MATLAB (kW)": m["P_loss"], "ΔP_loss (kW)": dp})
    return pd.DataFrame(rows)


CMP_FORMAT = {
    "P_served Py (kW)": st.column_config.NumberColumn(format="%.0f"),
    "P_served MATLAB (kW)": st.column_config.NumberColumn(format="%.0f"),
    "V_min Py (p.u.)": st.column_config.NumberColumn(format="%.4f"),
    "V_min MATLAB (p.u.)": st.column_config.NumberColumn(format="%.4f"),
    "ΔV_min (p.u.)": st.column_config.NumberColumn(format="%+.4f"),
    "P_loss Py (kW)": st.column_config.NumberColumn(format="%.2f"),
    "P_loss MATLAB (kW)": st.column_config.NumberColumn(format="%.2f"),
    "ΔP_loss (kW)": st.column_config.NumberColumn(format="%+.2f")}


def side_by_side(p, m):
    st.dataframe(pd.DataFrame({
        "Quantity": ["Ties closed", "Lines opened", "Shed buses", "P_served (kW)", "V_min (p.u.)", "V_min bus",
                     "P_loss (kW)"],
        "Python": [fmt_pairs(p["closed_ties"]), fmt_pairs(p["opened_lines"]), fmt_buses(p["shed_buses"]),
                   f"{p['P_served']:.0f}", f"{p['V_min']:.4f}", str(p["V_min_bus"]), f"{p['P_loss']:.2f}"],
        "MATLAB": [fmt_pairs(m["closed_ties"]), fmt_pairs(m["opened_lines"]), fmt_buses(m["shed_buses"]),
                   f"{m['P_served']:.0f}", f"{m['V_min']:.4f}", str(m["V_min_bus"]), f"{m['P_loss']:.2f}"]}),
        hide_index=True, width="stretch")


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### ⚡ Service Restoration")
    st.caption("IEEE 33-bus distribution feeder")
    line_names = [f"{f}–{t}" for f, t, _, _ in net.LINES]
    pick = st.selectbox("Faulted line", line_names, index=line_names.index("29–30"))
    f, t = (int(x) for x in pick.split("–"))
    step_mode = st.toggle("Presentation mode", help="Reveal the method one step at a time.")
    st.divider()
    with st.expander("Advanced settings", expanded=False):
        shed_mode = st.segmented_control("Load shedding", ["Whole bus", "Partial"], default="Whole bus",
                                         help="Whole bus: each load is fully on or fully off (as in the MATLAB "
                                              "prototype). Partial: any share from 0 to 100 %.")
        whole_bus = shed_mode != "Partial"
        st.markdown(
            rf"""<div class="muted">
Load weight w<sub>i</sub> = 1<br>
S<sub>max</sub> = {eng.S_MAX_KVA / 1000:.0f} MVA at the substation<br>
Switching penalty {eng.SWITCH_COST_KW:.0f} kW per operation<br>
{eng.V_MIN:.2f} ≤ V ≤ {eng.V_MAX:.2f} p.u.<br>
Voltage-floor step {eng.V_STEP} p.u.
</div>""", unsafe_allow_html=True)
    st.divider()
    st.caption("Graph (BFS) → MILP (LinDistFlow) → FBS")

with st.spinner(f"Solving fault {f}–{t}…"):
    try:
        res = solve(f, t, whole_bus)
    except Exception as exc:
        st.error(f"The engine failed for fault {f}–{t}: {exc}")
        st.stop()

# --------------------------------------------------------- step selection
key = f"step::{f}-{t}"
st.session_state.setdefault(key, 0)
step = len(STEPS) - 1
if step_mode:
    step = st.session_state[key]

# ------------------------------------------------------------------- header
n_ops = len(res["closed_ties"]) + len(res["opened_lines"])
st.markdown(f"""<div class="app-header">
<div><div class="app-title">Service Restoration Dashboard</div>
<div class="app-sub">IEEE 33-bus feeder · 12.66 kV · 3715 kW total load</div></div>
<div><span class="chip chip-fault">Fault on line {f}–{t}</span>
<span class="chip">{'Whole-bus' if whole_bus else 'Partial'} shedding</span></div></div>""",
            unsafe_allow_html=True)

if step_mode:
    c1, c2, c3 = st.columns([1, 1, 8], vertical_alignment="center")
    if c1.button("◀ Back", disabled=step == 0, width="stretch"):
        st.session_state[key] -= 1
        st.rerun()
    if c2.button("Next ▶", disabled=step == len(STEPS) - 1, type="primary", width="stretch"):
        st.session_state[key] += 1
        st.rerun()
    c3.progress((step + 1) / len(STEPS), text=f"Step {step} of {len(STEPS) - 1} · {STEPS[step]}")

P_total = net.total_load_kw()
ok = res["V_min"] >= eng.V_MIN - 1e-6
restored_kw = max(res["P_out"] - res["P_shed"] - net.total_load_kw(res["unserved_buses"]), 0)
cols = st.columns(6)
if step >= 1:
    kpi(cols[0], "Load lost", f"{res['P_out']:.0f}", " kW", f"{len(res['dead_buses'])} buses dead")
else:
    kpi(cols[0], "Total load", f"{P_total:.0f}", " kW", "33 buses")
if step >= 4:
    kpi(cols[1], "Load served", f"{res['P_served']:.0f}", " kW", f"{100 * res['P_served'] / P_total:.1f} % of total")
    kpi(cols[2], "Restored", f"{restored_kw:.0f}", " kW",
        f"{100 * restored_kw / res['P_out']:.0f} % of lost load" if res["P_out"] else "nothing lost")
    kpi(cols[3], "Load shed", f"{res['P_shed']:.0f}", " kW", f"{len(res['shed_buses'])} bus" + ("" if len(res["shed_buses"]) == 1 else "es"))
    pill = '<span class="pill pill-ok">within limit</span>' if ok else '<span class="pill pill-bad">below 0.90</span>'
    kpi(cols[4], "Minimum voltage", f"{res['V_min']:.4f}", " p.u.", f"bus {res['V_min_bus']} {pill}")
    d = res["P_loss"] - res["P_loss_base"]
    kpi(cols[5], "Power loss", f"{res['P_loss']:.2f}", " kW", f"{d:+.2f} vs base")
else:
    for c, lab in zip(cols[1:], ["Load served", "Restored", "Load shed", "Minimum voltage", "Power loss"]):
        kpi(c, lab, "—", "", "after restoration")

if saved_results_are_stale():
    st.warning("The engine files have changed since the saved results were made. In the terminal run "
               "`python precompute_all.py` once, then press R.")
for w in res.get("warnings", []):
    st.warning(f"Engine note: {w}")

if step >= 3 and res["unserved_buses"]:
    st.warning(f"No switching can reach buses {fmt_buses(res['unserved_buses'])}. "
               "The fault cuts them off from the substation and from every tie.")

st.write("")

# ------------------------------------------------------------------- tabs
tab_net, tab_steps, tab_v, tab_all, tab_cmp = st.tabs(
    ["Network", "Method steps", "Voltage profile", "All faults", "Compare with MATLAB"])

with tab_net:
    left, right = st.columns([7, 3], gap="large")
    with left:
        views = ["Base", "Faulted", "Restored"]
        auto = "Base" if step == 0 else "Faulted" if step < 3 else "Restored"
        if step_mode:
            view = auto
        else:
            view = st.segmented_control("View", views, default="Restored", label_visibility="collapsed") or "Restored"
        st.plotly_chart(plotting.draw_network(res, view.lower()), config=PLOT_CONFIG, width="stretch")
        st.caption("■ closed switch · □ open switch · blue = closed during restoration · "
                   "orange = opened during restoration · numbers = switching order. Hover for details.")
        if step >= 3:
            with st.expander("Status of all 37 switches"):
                sw = pd.DataFrame(plotting.switch_table(res))
                st.dataframe(sw.style.apply(lambda r: ["background-color: #fff4e5" if r["Changed"] else ""
                                                       for _ in r], axis=1),
                             hide_index=True, width="stretch", height=320)
    with right:
        with st.container(border=True):
            st.markdown("**Switching sequence**")
            if step >= 3:
                seq = pd.DataFrame(plotting.switching_sequence(res))
                st.dataframe(seq, hide_index=True, width="stretch")
                st.markdown(f'<span class="muted">{n_ops} switching operations besides isolating the fault. '
                            'The numbers match the badges on the diagram. Lines are opened before ties are '
                            'closed, so the feeder never has a loop.</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Shown at step 3.</span>', unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("**Power loss**")
            loss = pd.DataFrame({"Case": ["Base", "After fault", "After restoration"],
                                 "P_loss (kW)": [res["P_loss_base"], res["P_loss_fault"],
                                                 res["P_loss"] if step >= 4 else None]})
            st.dataframe(loss, hide_index=True, width="stretch",
                         column_config={"P_loss (kW)": st.column_config.NumberColumn(format="%.2f")})

with tab_steps:
    a, b = st.columns(2, gap="large")
    with a:
        with st.container(border=True):
            step_header(1, "Dead zone (BFS)")
            if step >= 1:
                st.markdown(f"Removing line **{f}–{t}** and searching from bus 1 leaves "
                            f"**{len(res['dead_buses'])} buses** without supply.")
                st.markdown(f'<span class="muted">Buses: {fmt_buses(res["dead_buses"])}</span>',
                            unsafe_allow_html=True)
                st.markdown(f"P<sub>out</sub> = **{res['P_out']:.0f} kW**", unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Waiting for the fault.</span>', unsafe_allow_html=True)
        with st.container(border=True):
            step_header(3, "Switching plan (MILP, LinDistFlow)")
            if step >= 3:
                st.markdown(f"Close **{fmt_pairs(res['closed_ties'])}** · Open **{fmt_pairs(res['opened_lines'])}**")
                if res["shed_buses"]:
                    word = "bus" if len(res["shed_buses"]) == 1 else "buses"
                    st.markdown(f"Shed {word} **{fmt_buses(res['shed_buses'])}** "
                                f"(P<sub>shed</sub> = **{res['P_shed']:.0f} kW**)", unsafe_allow_html=True)
                else:
                    st.markdown("No load shed.")
                st.markdown('<span class="muted">Objective: maximise Σ w<sub>i</sub>P<sub>i</sub>x<sub>i</sub> '
                            'minus 1 kW per switching operation, subject to radial topology, power balance, '
                            'voltage drop and S<sub>max</sub>.</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Shown at step 3.</span>', unsafe_allow_html=True)
    with b:
        with st.container(border=True):
            step_header(2, "Candidate ties")
            if step >= 2:
                st.markdown(f"Ties linking the dead zone to the live network: "
                            f"**{fmt_pairs(res.get('candidate_ties', []))}**")
                st.markdown('<span class="muted">The MILP may also close other ties and open healthy lines '
                            'to share the load.</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Shown at step 2.</span>', unsafe_allow_html=True)
        with st.container(border=True):
            step_header(4, "FBS check and voltage-floor loop")
            if step >= 4 and res["v_floor_rounds"]:
                rounds = pd.DataFrame([{"Round": i + 1, "MILP floor (p.u.)": fl, "FBS V_min (p.u.)": vm,
                                        "Result": "Pass" if vm == vm and vm >= eng.V_MIN - 1e-6 else "Raise floor"}
                                       for i, (fl, vm) in enumerate(res["v_floor_rounds"])])
                st.dataframe(rounds, hide_index=True, width="stretch", column_config={
                    "MILP floor (p.u.)": st.column_config.NumberColumn(format="%.4f"),
                    "FBS V_min (p.u.)": st.column_config.NumberColumn(format="%.4f")})
                st.markdown('<span class="muted">If FBS gives V below 0.90 p.u., the MILP voltage floor rises '
                            'by 0.0025 p.u. and the MILP is solved again.</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Shown at step 4.</span>', unsafe_allow_html=True)

with tab_v:
    if step >= 1:
        show = ["base", "faulted"] + (["restored"] if step >= 4 else [])
        st.plotly_chart(plotting.voltage_profile(res, show), config=PLOT_CONFIG, width="stretch")
        with st.expander("Voltage table"):
            st.dataframe(pd.DataFrame({"Bus": range(1, net.N_BUS + 1), "Base (p.u.)": res["V_base"],
                                       "After fault (p.u.)": res["V_fault"],
                                       "After restoration (p.u.)": res["V_rest"]}).round(4),
                         hide_index=True, width="stretch", height=420)
    else:
        st.plotly_chart(plotting.voltage_profile(res, ["base"]), config=PLOT_CONFIG, width="stretch")

with tab_all:
    files = results_io.list_result_files(CACHE)
    if not files:
        st.info("Run `python precompute_all.py` once to fill this table.")
    else:
        rows = []
        for p in files:
            r = results_io.load_result(p)
            rows.append({"Fault": fmt_pairs([r["fault"]]), "P_out (kW)": round(r["P_out"]),
                         "Ties closed": fmt_pairs(r["closed_ties"]), "Lines opened": fmt_pairs(r["opened_lines"]),
                         "Shed (kW)": round(r["P_shed"]), "Served (kW)": round(r["P_served"]),
                         "Served (%)": round(100 * r["P_served"] / P_total, 1),
                         "V_min (p.u.)": round(r["V_min"], 4), "V_min bus": r["V_min_bus"],
                         "P_loss (kW)": round(r["P_loss"], 2)})
        df = pd.DataFrame(rows)
        st.dataframe(df, hide_index=True, width="stretch", height=560,
                     column_config={"Served (%)": st.column_config.ProgressColumn(
                         "Served (%)", min_value=0, max_value=100, format="%.1f %%")})
        st.download_button("Download CSV", df.to_csv(index=False).encode(), "comparison_table.csv", "text/csv")

with tab_cmp:
    files = results_io.list_result_files(MATLAB_DIR) if MATLAB_DIR.exists() else []
    mres = load_matlab_results(str(MATLAB_DIR), tuple((p.name, p.stat().st_mtime) for p in files))
    up = None
    if mres:
        st.markdown(f'<span class="muted">Read automatically from <code>matlab\\results\\</code>: '
                    f'{len(mres)} MATLAB result files (made by <code>run_all_faults.m</code>).</span>',
                    unsafe_allow_html=True)
        st.markdown(f"##### Fault {f}–{t}: Python vs MATLAB")
        if (f, t) in mres:
            side_by_side(solve(f, t, True), mres[(f, t)])
            if not whole_bus:
                st.caption("The MATLAB files use whole-bus shedding, so this table uses the Python whole-bus result.")
        else:
            st.info(f"No MATLAB result for fault {f}–{t} in matlab\\results\\.")
        st.markdown("##### All faults")
        order = {net.edge(a, b): i for i, (a, b, _, _) in enumerate(net.LINES)}
        df = compare_rows(sorted(mres.items(), key=lambda kv: order.get(net.edge(*kv[0]), 99)))
        n_same = int((df["Match"] == "✅ same").sum())
        (st.success if n_same == len(df) else st.warning)(
            f"{n_same} of {len(df)} faults give the same result in MATLAB and Python.")
        st.dataframe(df, hide_index=True, width="stretch", height=min(40 + 35 * len(df), 620),
                     column_config=CMP_FORMAT)
        st.download_button("Download comparison CSV", df.to_csv(index=False).encode(), "python_vs_matlab.csv",
                           "text/csv")
        st.markdown('<span class="muted">Δ = MATLAB − Python. "Same" means the same ties, opened lines and '
                    'shed buses, and |ΔV_min| < 0.0001 p.u., |ΔP_loss| < 0.01 kW.</span>', unsafe_allow_html=True)
    else:
        st.info("No MATLAB results found yet. In MATLAB, go to the matlab folder and type run_all_faults. "
                "It saves results\\results_f_t.mat for every fault, and this tab then reads them "
                "automatically (press R to refresh).")

    with st.expander("Upload MATLAB .mat files yourself (optional)"):
        st.markdown('<span class="muted">Choose one or more results_f_t.mat files from anywhere on your '
                    'computer.</span>', unsafe_allow_html=True)
        ups = st.file_uploader("MATLAB results", type="mat", accept_multiple_files=True,
                               label_visibility="collapsed")
        loaded = []
        for u in ups or []:
            try:
                m = results_io.load_result(u, u.name)
                loaded.append((tuple(m["fault"]), m))
            except Exception as exc:
                st.error(f"Could not read {u.name}: {exc}")
        if loaded:
            st.dataframe(compare_rows(loaded), hide_index=True, width="stretch", column_config=CMP_FORMAT)
