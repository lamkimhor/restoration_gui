"""Service Restoration Dashboard for the IEEE 33-bus feeder (case33bw).

Put a fault on any line and follow the method:
Graph (BFS dead zone) -> candidate ties -> MILP (LinDistFlow) -> FBS check.

Run:  streamlit run app.py
"""
from html import escape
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
                   initial_sidebar_state="auto")

# ---------------------------------------------------------------- styling
st.markdown("""
<style>
/* hide only the menu, Deploy button and footer: the header stays, because it holds the
   ">>" button that opens the sidebar again after it has been closed */
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"], #MainMenu, footer {visibility: hidden;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stExpandSidebarButton"] {visibility: visible !important;}
:root {--ink: #14202e; --ink-2: #5a6675; --line: #d9dfe7; --blue: #257de0; --good: #12833a; --bad: #d2322d;
  --warn: #fbb315;}
.stApp {background: #f4f6f9;}
.block-container {padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1480px;}
@media (min-width: 761px) {.block-container {padding-left: 2.5rem; padding-right: 2.5rem;}}
[data-testid="stMarkdownContainer"]:has(> div, > ol) {margin-bottom: 0;}

/* white panels */
[class*="st-key-card"] {background: #fff; border-color: var(--line); border-radius: 10px;}
.card-title {font-weight: 700; font-size: 1.05rem; color: var(--ink);}
.muted {color: var(--ink-2); font-size: 0.9rem; line-height: 1.5;}

/* page title */
.app-title {font-size: 1.7rem; font-weight: 700; color: var(--ink); line-height: 1.2;}
.app-sub {color: var(--ink-2); margin-top: 0.15rem;}

/* result summary */
.summary {display: flex; flex-wrap: wrap; background: #fff; border: 1px solid var(--line); border-radius: 10px;}
.outcome {flex: 1.25 1 26rem; padding: 1.15rem 1.4rem 1.2rem;}
.verdict {display: flex; flex-wrap: wrap; align-items: center; gap: 0.3rem 0.6rem; font-weight: 700; color: var(--ink);}
.verdict small {font-size: 0.92rem; font-weight: 400; color: var(--ink-2);}
.tag {padding: 0.12rem 0.6rem; border-radius: 5px; font-size: 0.88rem; font-weight: 700; white-space: nowrap;}
.tag-good {background: #e3f4e8; color: #0b5f29;}
.tag-warn {background: #fff0cc; color: #6e4a00;}
.tag-bad {background: #fce6e5; color: #a3211d;}
.tag-info {background: #e4effc; color: #1757ac;}
.served {font-size: 2.6rem; font-weight: 700; color: var(--ink); line-height: 1.15; margin-top: 0.35rem;}
.served span {font-size: 1.05rem; font-weight: 400; color: var(--ink-2); margin-left: 0.35rem;}
.bar {display: flex; gap: 2px; height: 14px; margin: 0.6rem 0 0.65rem; border-radius: 4px; overflow: hidden;}
.bar i {display: block; height: 100%;}
.key {display: flex; flex-wrap: wrap; gap: 0.25rem 1.3rem; font-size: 0.92rem; color: var(--ink-2);}
.key b {color: var(--ink);}
.key i {display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 0.4rem;}
.c-kept {background: #9fb0c3;} .c-restored {background: var(--good);} .c-shed {background: var(--warn);}
.c-off {background: var(--bad);}
.metrics {flex: 1 1 24rem; display: grid; grid-template-columns: 1fr 1fr; gap: 1px; background: var(--line);
  border-left: 1px solid var(--line); border-radius: 0 10px 10px 0; overflow: hidden;}
.metric {padding: 0.6rem 1.1rem; background: #fff;}
.metric-label {color: var(--ink-2); font-size: 0.95rem;}
.metric-value {font-size: 1.5rem; font-weight: 700; color: var(--ink); line-height: 1.25; white-space: nowrap;}
.metric-value span {font-size: 0.95rem; font-weight: 400; color: var(--ink-2); margin-left: 0.25rem;}
.metric-note {color: var(--ink-2); font-size: 0.9rem; line-height: 1.6;}

/* presentation mode: the five steps */
.steps {display: flex; gap: 0.35rem;}
.steps div {flex: 1; border-top: 4px solid #cfd6df; padding-top: 0.35rem; font-size: 0.92rem; color: var(--ink-2); line-height: 1.25;}
.steps .done {border-color: #8fbdf0;}
.steps .now {border-color: var(--blue); color: var(--ink); font-weight: 700;}
.say {font-size: 1.15rem; color: var(--ink); line-height: 1.5; max-width: 62rem;}

/* switching sequence, same badges as on the diagram */
.seq {list-style: none; margin: 0.2rem 0 0.4rem !important; padding: 0 !important;}
.seq li {display: flex; gap: 0.7rem; margin: 0 !important; padding: 0.5rem 0; border-bottom: 1px solid #e9edf2; line-height: 1.3;}
.seq li:last-child {border-bottom: 0;}
.seq .n {flex: none; min-width: 1.5rem; padding: 0 0.3rem; height: 1.5rem; border-radius: 0.75rem; color: #fff; font-weight: 700; font-size: 0.85rem;
  text-align: center; line-height: 1.5rem;}
.n-Open {background: #d9540b;} .n-Close {background: var(--blue);} .seq .n-Shed {background: var(--warn); color: var(--ink);}
.seq small {display: block; color: var(--ink-2); font-size: 0.88rem;}

/* power loss bars */
.loss {display: grid; grid-template-columns: 1fr auto; gap: 0.15rem 0.6rem; font-size: 0.95rem; color: var(--ink);}
.loss b {text-align: right; font-variant-numeric: tabular-nums;}
.loss div {grid-column: 1 / -1; height: 6px; border-radius: 3px; background: #e9edf2; margin-bottom: 0.5rem;}
.loss div i {display: block; height: 100%; border-radius: 3px; background: var(--blue);}

.step-title {font-weight: 700; font-size: 1.05rem; color: var(--ink);}
.step-num {display: inline-block; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--blue);
  color: #fff; text-align: center; line-height: 1.5rem; font-size: 0.85rem; margin-right: 0.5rem;}
.stTabs [data-baseweb="tab-list"] {gap: 0.4rem;}
.stTabs [data-baseweb="tab"] {padding: 0.6rem 0.7rem;}
.stTabs [data-baseweb="tab"] p {font-size: 1rem;}
[data-testid="stSidebar"] .muted, [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color: #b4c0cd !important; opacity: 1;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {color: inherit !important; opacity: 1;}
.brand {font-size: 1.25rem; font-weight: 700;}

/* phones: title clear of the menu button, and the diagram scrolls sideways instead of shrinking */
@media (max-width: 760px) {
  .block-container {padding: 3.8rem 1rem 2rem;}
  .served {font-size: 2.1rem;}
  .metrics {border-left: 0; border-top: 1px solid var(--line); border-radius: 0 0 10px 10px;}
  .metric {padding: 0.6rem 0.9rem;}
  .steps div {font-size: 0;}
  .steps .now {font-size: 0.92rem; flex: 4;}
  .st-key-diagram {overflow-x: auto;}
  .st-key-diagram > * {min-width: 820px;}
}
</style>
""", unsafe_allow_html=True)


def fmt_pairs(pairs):
    return ", ".join(f"{a}–{b}" for a, b in pairs) or "—"


def fmt_buses(buses):
    return ", ".join(map(str, buses)) or "—"


def html(text):
    st.markdown(text, unsafe_allow_html=True)


def metric(label, value, unit="", note=""):
    """One number of the summary, as HTML."""
    return (f'<div class="metric"><div class="metric-label">{label}</div><div class="metric-value">{value}'
            f'<span>{unit}</span></div><div class="metric-note">{note}</div></div>')


def load_bar(parts):
    """The total load as one bar. parts = [(css class, name, kW), ...]; empty parts are left out."""
    parts = [p for p in parts if p[2] > 0.5]
    total = sum(kw for _, _, kw in parts)
    bar = "".join(f'<i class="{c}" style="width:{100 * kw / total:.2f}%"></i>' for c, _, kw in parts)
    key = "".join(f'<span><i class="{c}"></i>{name} <b>{kw:.0f} kW</b></span>' for c, name, kw in parts)
    return f'<div class="bar">{bar}</div><div class="key">{key}</div>'


def sequence_items(res):
    """Rows of the switching list: (number, action, text, reason). Shed buses share one row, e.g. "4–11"."""
    rows = plotting.switching_sequence(res)
    sheds = [r["Step"] for r in rows if r["Action"] == "Shed"]
    items = []
    for r in rows:
        if r["Action"] == "Shed" and len(sheds) > 1:
            if r["Step"] == sheds[0]:
                items.append((f"{sheds[0]}–{sheds[-1]}", "Shed", f"Shed buses {fmt_buses(res['shed_buses'])}",
                              f"{res['P_shed']:.0f} kW in total, voltage limit"))
        else:
            items.append((r["Step"], r["Action"], f"{r['Action']} {r['Switch'][0].lower()}{r['Switch'][1:]}", r["Why"]))
    return items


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


LINE_NAMES = [f"{f}–{t}" for f, t, _, _ in net.LINES]


# A callback runs BEFORE the page is drawn again, so it can still change the "Faulted line" box.
def pick_from_diagram(chart_key):
    points = st.session_state[chart_key].selection.points
    name = points[0].get("customdata") if points else None
    name = name[0] if isinstance(name, (list, tuple)) else name
    if name in LINE_NAMES:                  # ties and buses have no line name, so they are ignored
        st.session_state["line"] = name


def pick_from_table(names):
    rows = st.session_state["fault_table"].selection.rows
    if rows:
        st.session_state["line"] = names[rows[0]]


def move_step(step_key, change):
    st.session_state[step_key] = min(max(st.session_state[step_key] + change, 0), len(STEPS) - 1)


# ------------------------------------------------------------------ sidebar
st.session_state.setdefault("line", "29–30")
with st.sidebar:
    html('<div class="brand">⚡ Service Restoration</div>')
    st.caption("IEEE 33-bus distribution feeder")
    pick = st.selectbox("Faulted line", LINE_NAMES, key="line")
    f, t = (int(x) for x in pick.split("–"))
    st.caption("You can also click a line on the network diagram, or a row in the All faults tab.")
    step_mode = st.toggle("Presentation mode", help="Reveal the method one step at a time.")
    with st.expander("Advanced settings", expanded=False):
        shed_mode = st.segmented_control("Load shedding", ["Whole bus", "Partial"], default="Whole bus",
                                         help="Whole bus: each load is fully on or fully off (as in the MATLAB "
                                              "prototype). Partial: any share from 0 to 100 %.")
        whole_bus = shed_mode != "Partial"
        html(rf"""<div class="muted">
Load weight w<sub>i</sub> = 1<br>
S<sub>max</sub> = {eng.S_MAX_KVA / 1000:.0f} MVA at the substation<br>
Switching penalty {eng.SWITCH_COST_KW:.0f} kW per operation<br>
{eng.V_MIN:.2f} ≤ V ≤ {eng.V_MAX:.2f} p.u.<br>
Voltage-floor step {eng.V_STEP} p.u.
</div>""")
    st.caption("Method: Graph (BFS) → MILP (LinDistFlow) → FBS")

with st.spinner(f"Solving fault {f}–{t}…"):
    try:
        res = solve(f, t, whole_bus)
    except Exception as exc:
        st.error(f"The engine failed for fault {f}–{t}: {exc}")
        st.stop()

# --------------------------------------------------------- step selection
key = f"step::{f}-{t}"
st.session_state.setdefault(key, 0)
step = st.session_state[key] if step_mode else len(STEPS) - 1

# ------------------------------------------------------------------- header
html(f"""<div class="app-title">{f'Fault on line {f}–{t}' if step >= 1 else 'Normal operation'}</div>
<div class="app-sub">IEEE 33-bus feeder, 12.66 kV, 3715 kW total load ·
{'whole-bus' if whole_bus else 'partial'} load shedding</div>""")

P_total = net.total_load_kw()
n_ops = len(res["closed_ties"]) + len(res["opened_lines"])
dead, shed, unserved = res["dead_buses"], res["shed_buses"], res["unserved_buses"]
unserved_kw = net.total_load_kw(unserved)
kept_kw = P_total - res["P_out"]            # load that never lost its supply
restored_kw = max(res["P_out"] - res["P_shed"] - unserved_kw, 0)


def count(n, word="bus"):
    return f"{n} {word}" if n == 1 else f"{n} {'buses' if word == 'bus' else word + 's'}"


if step_mode:
    say = [
        "Every bus is supplied from the substation at bus 1. All five tie switches are open.",
        f"The fault on line {f}–{t} is isolated. A search from bus 1 (BFS) cannot reach {count(len(dead))}, "
        f"so {res['P_out']:.0f} kW is lost.",
        (f"These open ties connect the dead zone to the live network: {fmt_pairs(res['candidate_ties'])}."
         if res.get("candidate_ties") else "No tie connects the dead zone to the live network."),
        (f"The MILP closes {fmt_pairs(res['closed_ties'])} and opens {fmt_pairs(res['opened_lines'])}."
         if res["closed_ties"] and res["opened_lines"] else
         f"The MILP closes {fmt_pairs(res['closed_ties'])}. No healthy line has to open." if res["closed_ties"] else
         "The MILP finds no useful switching operation."),
        f"The FBS load flow gives a minimum voltage of {res['V_min']:.4f} p.u. at bus {res['V_min_bus']} "
        f"and a power loss of {res['P_loss']:.2f} kW."]
    with st.container(border=True, key="card_steps"):
        html('<div class="steps">' + "".join(
            f'<div class="{"now" if i == step else "done" if i < step else ""}">{i}. {name}</div>'
            for i, name in enumerate(STEPS)) + "</div>")
        c1, c2, c3 = st.columns([8, 1.1, 1.1], vertical_alignment="center")
        with c1:
            html(f'<div class="say">{say[step]}</div>')
        c2.button("Back", icon=":material/arrow_back:", disabled=step == 0, width="stretch",
                  on_click=move_step, args=(key, -1))
        c3.button("Next", icon=":material/arrow_forward:", disabled=step == len(STEPS) - 1, type="primary",
                  width="stretch", on_click=move_step, args=(key, 1))

# ---------------------------------------------------------- result summary
if step == 0:
    tag, title, why = "tag-info", "Base case", "no fault yet"
    served_kw, parts = P_total, [("c-kept", "Supplied", P_total)]
    V, P_loss, note = res["V_base"], res["P_loss_base"], "before the fault"
elif step < 4:
    tag, title, why = "tag-bad", "Supply lost", f"{count(len(dead))} without power"
    served_kw = kept_kw
    parts = [("c-kept", "Still supplied", kept_kw), ("c-off", "Lost", res["P_out"])]
    V, P_loss, note = res["V_fault"], res["P_loss_fault"], "after the fault"
else:
    if res["P_served"] < 0.5:
        tag, title, why = "tag-bad", "Cannot be restored", "no tie reaches the dead zone"
    elif unserved or shed:
        tag, title = "tag-warn", "Partly restored"
        why = " and ".join(
            ([f"{count(len(shed))} {'switched off' if whole_bus else 'reduced'} to stay within the network limits"]
             if shed else []) + ([f"{count(len(unserved))} cannot be reached"] if unserved else []))
    else:
        tag, title, why = "tag-good", "Fully restored", "every bus has power again"
    served_kw = res["P_served"]
    parts = [("c-kept", "Never lost", kept_kw), ("c-restored", "Restored", restored_kw),
             ("c-shed", "Shed", res["P_shed"]), ("c-off", "Cannot be reached", unserved_kw)]
    V, P_loss = res["V_rest"], res["P_loss"]
    d = P_loss - res["P_loss_base"]
    note = f"{abs(d):.2f} kW {'less' if d < 0 else 'more'} than base"

V_low, V_bus = min((v, i + 1) for i, v in enumerate(V) if v > 0)
v_tag = ('<span class="tag tag-good">✓ within limit</span>' if V_low >= eng.V_MIN - 1e-6
         else '<span class="tag tag-bad">✕ below 0.90</span>')
if sum(v > 0 for v in V) == 1:
    v_tag = "(substation), no other bus has power"
lost = (metric("Load lost by the fault", f"{res['P_out']:.0f}", "kW", count(len(dead)) +
               (f", {100 * restored_kw / res['P_out']:.0f} % restored" if step >= 4 and res["P_out"] else ""))
        if step >= 1 else metric("Load lost by the fault", "0", "kW", "all 33 buses supplied"))
ops = (metric("Switching operations", n_ops, "", "besides isolating the fault") if step >= 3
       else metric("Switching operations", "—", "", "decided at step 3"))
html(f"""<div class="summary"><div class="outcome">
<div class="verdict"><span class="tag {tag}">{title}</span><small>{why}</small></div>
<div class="served">{served_kw:.0f} kW<span>served of {P_total:.0f} kW ({100 * served_kw / P_total:.1f}&nbsp;%)</span></div>
{load_bar(parts)}</div>
<div class="metrics">{lost}{metric("Minimum voltage", f"{V_low:.4f}", "p.u.", f"bus {V_bus} {v_tag}")}{
metric("Power loss", f"{P_loss:.2f}", "kW", note)}{ops}</div></div>""")

if saved_results_are_stale():
    st.warning("The engine files have changed since the saved results were made. In the terminal run "
               "`python precompute_all.py` once, then press R.")
for w in res.get("warnings", []):
    st.warning(f"Engine note: {w}")

if step >= 3 and res["unserved_buses"]:
    st.warning(f"No switching can reach buses {fmt_buses(res['unserved_buses'])}. "
               "The fault cuts them off from the substation and from every tie.")

# ------------------------------------------------------------------- tabs
tab_net, tab_steps, tab_v, tab_all, tab_cmp = st.tabs(
    ["Network", "Method steps", "Voltage profile", "All faults", "Compare with MATLAB"])

with tab_net:
    left, right = st.columns([2.7, 1])
    with left, st.container(border=True, key="card_network"):
        views = ["Base", "Faulted", "Restored"]
        if step_mode:
            view = "Base" if step == 0 else "Faulted" if step < 3 else "Restored"
        else:
            view = st.segmented_control("View", views, default="Restored", label_visibility="collapsed") or "Restored"
        # a new key for every fault and view, so an old click is forgotten
        chart_key = f"net_{f}_{t}_{view}_{step}"
        with st.container(key="diagram"):
            st.plotly_chart(plotting.draw_network(res, view.lower(),
                                                  res.get("candidate_ties", []) if step_mode and step == 2 else []),
                            config=PLOT_CONFIG, width="stretch", theme=None, key=chart_key,
                            on_select=lambda: pick_from_diagram(chart_key), selection_mode="points")
        html('<div class="muted">Click the switch in the middle of a line to put the fault there. Hover over a bus or '
             'a switch for details. Numbers show the switching order.</div>')
        if step >= 3:
            with st.expander("Status of all 37 switches"):
                sw = pd.DataFrame(plotting.switch_table(res))
                st.dataframe(sw.style.apply(lambda r: ["background-color: #fff4e5" if r["Changed"] else ""
                                                       for _ in r], axis=1),
                             hide_index=True, width="stretch", height=320)
    with right:
        with st.container(border=True, key="card_sequence"):
            html('<div class="card-title">Switching sequence</div>')
            if step >= 3:
                html('<ol class="seq">' + "".join(
                    f'<li><span class="n n-{action}">{number}</span><div><b>{escape(what)}</b>'
                    f'<small>{escape(why)}</small></div></li>'
                    for number, action, what, why in sequence_items(res)) + "</ol>")
                html('<div class="muted">Lines open before ties close, so the feeder never has a loop.</div>')
            else:
                html('<div class="muted">Shown at step 3.</div>')
        with st.container(border=True, key="card_loss"):
            html('<div class="card-title">Power loss</div>')
            cases = [("Base", res["P_loss_base"])]
            if step >= 1:
                cases.append(("After fault", res["P_loss_fault"]))
            if step >= 4:
                cases.append(("After restoration", res["P_loss"]))
            top = max([kw for _, kw in cases] + [1])
            html('<div class="loss">' + "".join(
                f'<span>{name}</span><b>{kw:.2f} kW</b><div><i style="width:{100 * kw / top:.1f}%"></i></div>'
                for name, kw in cases) + "</div>")

with tab_steps:
    a, b = st.columns(2)
    with a:
        with st.container(border=True, key="card_step1"):
            step_header(1, "Dead zone (BFS)")
            if step >= 1:
                st.markdown(f"Removing line **{f}–{t}** and searching from bus 1 leaves "
                            f"**{len(res['dead_buses'])} buses** without supply.")
                st.markdown(f'<span class="muted">Buses: {fmt_buses(res["dead_buses"])}</span>',
                            unsafe_allow_html=True)
                st.markdown(f"P<sub>out</sub> = **{res['P_out']:.0f} kW**", unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Waiting for the fault.</span>', unsafe_allow_html=True)
        with st.container(border=True, key="card_step3"):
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
        with st.container(border=True, key="card_step2"):
            step_header(2, "Candidate ties")
            if step >= 2:
                st.markdown(f"Ties linking the dead zone to the live network: "
                            f"**{fmt_pairs(res.get('candidate_ties', []))}**")
                st.markdown('<span class="muted">The MILP may also close other ties and open healthy lines '
                            'to share the load.</span>', unsafe_allow_html=True)
            else:
                st.markdown('<span class="muted">Shown at step 2.</span>', unsafe_allow_html=True)
        with st.container(border=True, key="card_step4"):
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

with tab_v, st.container(border=True, key="card_voltage"):
    if step >= 1:
        show = ["base", "faulted"] + (["restored"] if step >= 4 else [])
        st.plotly_chart(plotting.voltage_profile(res, show), config=PLOT_CONFIG, width="stretch", theme=None)
        with st.expander("Voltage table"):
            st.dataframe(pd.DataFrame({"Bus": range(1, net.N_BUS + 1), "Base (p.u.)": res["V_base"],
                                       "After fault (p.u.)": res["V_fault"],
                                       "After restoration (p.u.)": res["V_rest"]}).round(4),
                         hide_index=True, width="stretch", height=420)
    else:
        st.plotly_chart(plotting.voltage_profile(res, ["base"]), config=PLOT_CONFIG, width="stretch", theme=None)

with tab_all, st.container(border=True, key="card_all"):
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
        n_full = int((df["Served (kW)"] >= P_total - 0.5).sum())
        html(f'<div class="card-title">{n_full} of {len(df)} faults can be fully restored</div>'
             '<div class="muted">Tick the box at the left of a row to open that fault. '
             'Click a column name to sort.</div>')
        st.dataframe(df, hide_index=True, width="stretch", height=560, key="fault_table",
                     on_select=lambda: pick_from_table(list(df["Fault"])), selection_mode="single-row",
                     column_config={"V_min (p.u.)": st.column_config.NumberColumn(format="%.4f"),
                                    "P_loss (kW)": st.column_config.NumberColumn(format="%.2f"),
                                    "Served (%)": st.column_config.ProgressColumn(
                         "Served (%)", min_value=0, max_value=100, format="%.1f %%")})
        st.download_button("Download CSV", df.to_csv(index=False).encode(), "comparison_table.csv", "text/csv")

with tab_cmp, st.container(border=True, key="card_compare"):
    files = results_io.list_result_files(MATLAB_DIR) if MATLAB_DIR.exists() else []
    mres = load_matlab_results(str(MATLAB_DIR), tuple((p.name, p.stat().st_mtime) for p in files))
    up = None
    if mres:
        st.markdown(f'<span class="muted">Read automatically from <code>matlab\\results</code>: '
                    f'{len(mres)} MATLAB result files (made by <code>run_all_faults.m</code>).</span>',
                    unsafe_allow_html=True)
        st.markdown(f"**Fault {f}–{t}: Python vs MATLAB**")
        if (f, t) in mres:
            side_by_side(solve(f, t, True), mres[(f, t)])
            if not whole_bus:
                st.caption("The MATLAB files use whole-bus shedding, so this table uses the Python whole-bus result.")
        else:
            st.info(f"No MATLAB result for fault {f}–{t} in matlab\\results\\.")
        st.markdown("**All faults**")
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
