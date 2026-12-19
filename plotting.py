"""Interactive Plotly figures for the GUI: the 33-bus network diagram and the voltage profile."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

import network33 as net

# Status colours (state of a bus or line)
GOOD = "#0aac23"        # energized
WARNING = "#fbb315"     # load shed
CRITICAL = "#dc3c3d"    # dead / fault
NEUTRAL = "#b8bec7"     # open switch
SOURCE = "#191919"      # substation
SWITCH = "#3d4450"      # switch symbol (not operated)
OP_CLOSE = "#257de0"    # switch closed during restoration
OP_OPEN = "#e8590c"     # switch opened during restoration
# Series colours (curves on the voltage profile)
SERIES = {"base": "#257de0", "faulted": "#f47230", "restored": "#00b894"}
TEXT, TEXT_2, GRID = "#191919", "#666666", "#eceff3"
FONT = dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", size=13, color=TEXT)
V_LIMIT = 0.90


def _base_layout(fig, height):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=10, b=10), font=FONT,
        paper_bgcolor="white", plot_bgcolor="white",
        hoverlabel=dict(bgcolor="white", bordercolor="#d0d5dd", font=dict(family=FONT["family"], size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, font=dict(size=12),
                    bgcolor="rgba(0,0,0,0)"),
    )
    return fig


def network_state(res: dict, view: str) -> dict:
    """Which lines conduct and the state of every bus, for view = 'base', 'faulted' or 'restored'."""
    fault = res["fault"]
    if view == "base":
        lines, shed = net.closed_lines(), []
    elif view == "faulted":
        lines, shed = net.closed_lines(fault), []
    else:
        lines = net.closed_lines(fault, res["closed_ties"], res["opened_lines"])
        shed = res["shed_buses"]
    live = net.energized(lines)
    state = {b: ("shed" if b in shed else "live" if b in live else "dead") for b in net.LOADS}
    return {"lines": lines, "live": live, "state": state}


def _curve(p, q, bend):
    """Points along a gentle arc from p to q (used for tie lines)."""
    (x1, y1), (x2, y2) = p, q
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    cx, cy = mx - dy * bend, my + dx * bend
    s = np.linspace(0, 1, 30)
    xs = (1 - s) ** 2 * x1 + 2 * (1 - s) * s * cx + s ** 2 * x2
    ys = (1 - s) ** 2 * y1 + 2 * (1 - s) * s * cy + s ** 2 * y2
    return list(xs), list(ys)


def _switching_steps(res: dict) -> list[tuple]:
    """(action, element, why) in the order an operator would do them.

    1. isolate the fault, 2. open sectionalizing lines (so no loop is made), 3. disconnect the
    loads to shed, 4. close the tie switches to re-energize the dead zone.
    element is a line (from, to) or a bus number.
    """
    steps = [("Open", net.edge(*res["fault"]), "isolate the fault")]
    steps += [("Open", net.edge(a, b), "keep the feeder radial") for a, b in res["opened_lines"]]
    steps += [("Shed", b, f"{res['shed_kw'].get(b, 0):.0f} kW, voltage limit") for b in res["shed_buses"]]
    steps += [("Close", net.edge(a, b), "re-energize the dead zone") for a, b in res["closed_ties"]]
    return steps


def switching_sequence(res: dict) -> list[dict]:
    """The switching steps as table rows for the GUI."""
    ties = {net.edge(f, t) for f, t, _, _ in net.TIES}
    rows = []
    for i, (action, el, why) in enumerate(_switching_steps(res), 1):
        name = f"Bus {el} load" if action == "Shed" else f"{'Tie' if el in ties else 'Line'} {el[0]}–{el[1]}"
        rows.append({"Step": i, "Action": action, "Switch": name, "Why": why})
    return rows


def switch_table(res: dict) -> list[dict]:
    """State of every switch (32 lines + 5 ties): normal state and state after restoration."""
    fault = net.edge(*res["fault"])
    closed_after = net.closed_lines(fault, res["closed_ties"], res["opened_lines"])
    ties = {net.edge(f, t) for f, t, _, _ in net.TIES}
    rows = []
    for f, t, _, _ in net.LINES + net.TIES:
        e = net.edge(f, t)
        is_tie = e in ties
        normal = "Open" if is_tie else "Closed"
        after = "Closed" if e in closed_after else "Open"
        note = "faulted line" if e == fault else ("operated" if after != normal else "")
        rows.append({"Switch": f"{'Tie' if is_tie else 'Line'} {f}–{t}", "Normal": normal, "After": after,
                     "Changed": note})
    return rows


def draw_network(res: dict, view: str = "restored", voltages=None):
    st_ = network_state(res, view)
    pos = net.POS
    fault = net.edge(*res["fault"])
    ties = {net.edge(f, t) for f, t, _, _ in net.TIES}
    v = {"base": res["V_base"], "faulted": res["V_fault"], "restored": res["V_rest"]}[view]

    groups = {  # name -> (colour, width, dash, xs, ys)
        "Energized line": [GOOD, 3, "solid", [], []],
        "De-energized line": [CRITICAL, 2, "dot", [], []],
        "Closed tie": [GOOD, 5, "solid", [], []],
        "Open tie": [NEUTRAL, 1.5, "dash", [], []],
        "Opened line": [NEUTRAL, 2, "dot", [], []],
    }
    hover_x, hover_y, hover_t = [], [], []
    (fx1, fy1), (fx2, fy2) = pos[fault[0]], pos[fault[1]]
    mids = {fault: ((fx1 + fx2) / 2, (fy1 + fy2) / 2)}
    for f, t, r, x in net.LINES + net.TIES:
        e = net.edge(f, t)
        if e == fault and view != "base":
            continue
        is_tie = e in ties
        closed = e in st_["lines"]
        if is_tie:
            name = "Closed tie" if closed else "Open tie"
            xs, ys = _curve(pos[f], pos[t], 0.18 if pos[f][1] == pos[t][1] else 0.12)
        else:
            if not closed:
                name = "Opened line"
            else:
                name = "Energized line" if f in st_["live"] else "De-energized line"
            xs, ys = [pos[f][0], pos[t][0]], [pos[f][1], pos[t][1]]
        g = groups[name]
        g[3] += xs + [None]
        g[4] += ys + [None]
        mid = len(xs) // 2
        mids[e] = (xs[mid], ys[mid]) if is_tie else ((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2)
        hover_x.append(xs[mid] if is_tie else (xs[0] + xs[1]) / 2)
        hover_y.append(ys[mid] if is_tie else (ys[0] + ys[1]) / 2)
        hover_t.append(f"<b>{'Tie' if is_tie else 'Line'} {f}–{t}</b><br>{name}<br>R = {r} Ω, X = {x} Ω")

    fig = go.Figure()
    for name, (color, width, dash, xs, ys) in groups.items():
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=name, hoverinfo="skip",
                                     line=dict(color=color, width=width, dash=dash)))
    # invisible points at line midpoints carry the line hover text
    fig.add_trace(go.Scatter(x=hover_x, y=hover_y, mode="markers", showlegend=False,
                             marker=dict(size=14, color="rgba(0,0,0,0)"), hovertext=hover_t,
                             hoverinfo="text"))
    if view != "base":
        (x1, y1), (x2, y2) = pos[fault[0]], pos[fault[1]]
        fig.add_trace(go.Scatter(x=[x1, x2], y=[y1, y2], mode="lines", showlegend=False, hoverinfo="skip",
                                 line=dict(color=CRITICAL, width=4)))
        fig.add_trace(go.Scatter(x=[(x1 + x2) / 2], y=[(y1 + y2) / 2], mode="markers", name="Fault",
                                 marker=dict(symbol="x", size=18, color=CRITICAL,
                                             line=dict(color="white", width=2)),
                                 hovertext=[f"<b>Fault on line {fault[0]}–{fault[1]}</b>"], hoverinfo="text"))

    # ---- switch symbols at the middle of every line and tie ----
    normal_closed = {net.edge(f, t) for f, t, _, _ in net.LINES}
    step_no = {}
    if view == "restored":
        for i, (action, el, _) in enumerate(_switching_steps(res), 1):
            if action != "Shed":
                step_no[el] = i
    elif view == "faulted":
        step_no[fault] = 1
    sym = {  # name -> (marker symbol, fill, border, size)
        "Switch closed": ("square", SWITCH, "white", 11),
        "Switch open": ("square-open", SWITCH, SWITCH, 11),
        "Closed in restoration": ("square", OP_CLOSE, "white", 17),
        "Opened in restoration": ("square-open", OP_OPEN, OP_OPEN, 17),
    }
    pts = {k: ([], [], []) for k in sym}
    badges = []
    for f, t, r, x in net.LINES + net.TIES:
        e = net.edge(f, t)
        mx, my = mids[e]
        if e == fault and view != "base":
            my += 0.4                      # draw this switch just above the fault mark, not on top of it
        closed = e in st_["lines"]
        was = e in normal_closed
        if e in step_no:
            name = "Closed in restoration" if closed else "Opened in restoration"
            badges.append((mx, my, step_no[e], OP_CLOSE if closed else OP_OPEN))
        else:
            name = "Switch closed" if closed else "Switch open"
        kind = "Tie" if not was else "Line"
        pts[name][0].append(mx)
        pts[name][1].append(my)
        pts[name][2].append(f"<b>Switch on {kind.lower()} {f}–{t}</b><br>Normally {'closed' if was else 'open'}"
                            f"<br>Now {'closed' if closed else 'open'}"
                            + (f"<br>Switching step {step_no[e]}" if e in step_no else ""))
    for name, (symbol, color, border, size) in sym.items():
        xs, ys, tx = pts[name]
        if xs or name.startswith("Switch"):
            fig.add_trace(go.Scatter(x=xs or [None], y=ys or [None], mode="markers", name=name,
                                     marker=dict(symbol=symbol, size=size, color=color,
                                                 line=dict(color=border, width=2.5 if symbol.endswith("open") else 1.5)),
                                     hovertext=tx, hoverinfo="text"))
    for mx, my, n, color in badges:
        fig.add_annotation(x=mx, y=my, text=f"<b>{n}</b>", showarrow=False, yshift=19,
                           font=dict(color="white", size=11), bgcolor=color, bordercolor=color, borderpad=3)

    labels = {"live": ("Energized bus", GOOD), "dead": ("Dead bus", CRITICAL), "shed": ("Load shed", WARNING)}
    for key, (name, color) in labels.items():
        buses = [b for b in net.LOADS if st_["state"][b] == key and b != net.SOURCE]
        if not buses:
            continue
        text = []
        for b in buses:
            p, q = net.LOADS[b]
            vt = f"{v[b - 1]:.4f} p.u." if v[b - 1] > 0 else "no supply"
            text.append(f"<b>Bus {b}</b> · {name}<br>Load {p} kW / {q} kvar<br>|V| = {vt}")
        fig.add_trace(go.Scatter(
            x=[pos[b][0] for b in buses], y=[pos[b][1] for b in buses], mode="markers+text", name=name,
            marker=dict(size=24, color=color, line=dict(color="white", width=2)),
            text=[str(b) for b in buses], textfont=dict(color="white", size=10, family=FONT["family"]),
            hovertext=text, hoverinfo="text"))
    sx, sy = pos[net.SOURCE]
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", name="Substation",
                             marker=dict(symbol="square", size=28, color=SOURCE, line=dict(color="white", width=2)),
                             text=["1"], textfont=dict(color="white", size=10),
                             hovertext=["<b>Bus 1 · Substation</b><br>12.66 kV, V = 1.00 p.u."], hoverinfo="text"))

    _base_layout(fig, 520)
    fig.update_xaxes(visible=False, range=[-0.8, 17.8])
    fig.update_yaxes(visible=False, range=[-4.8, 3.2], scaleanchor=None)
    fig.update_layout(legend=dict(y=-0.02, yanchor="top"), margin=dict(t=10, b=70))
    return fig


def voltage_profile(res: dict, show=("base", "faulted", "restored")):
    """Voltage at every bus. Dead buses (V = 0) are left as gaps."""
    buses = np.arange(1, net.N_BUS + 1)
    names = {"base": ("V_base", "Base case"), "faulted": ("V_fault", "After fault"),
             "restored": ("V_rest", "After restoration")}
    fig = go.Figure()
    for key in show:
        var, label = names[key]
        y = np.where(res[var] > 0, res[var], np.nan)
        fig.add_trace(go.Scatter(x=buses, y=y, name=label, mode="lines+markers", connectgaps=False,
                                 line=dict(color=SERIES[key], width=2),
                                 marker=dict(size=8, color=SERIES[key], line=dict(color="white", width=2)),
                                 hovertemplate=label + ": %{y:.4f} p.u.<extra></extra>"))
    fig.add_hline(y=V_LIMIT, line=dict(color=TEXT_2, width=1.5, dash="dash"))
    fig.add_annotation(x=0.6, y=V_LIMIT, text="limit 0.90 p.u.", showarrow=False,
                       xanchor="left", yanchor="bottom", font=dict(color=TEXT_2, size=11))
    if "restored" in show and res["V_min"] > 0:
        fig.add_annotation(x=res["V_min_bus"], y=res["V_min"], ax=-60, ay=-45,
                           text=f"V<sub>min</sub> = {res['V_min']:.4f} p.u. (bus {res['V_min_bus']})",
                           arrowhead=0, arrowcolor=TEXT_2, font=dict(size=11, color=TEXT),
                           bgcolor="white", bordercolor="#d0d5dd", borderpad=3)
    _base_layout(fig, 380)
    fig.update_layout(hovermode="x unified", margin=dict(t=40, l=60))
    fig.update_xaxes(title="Bus", tickmode="linear", dtick=1, range=[0.4, net.N_BUS + 0.6], showgrid=False,
                     linecolor="#d0d5dd", tickfont=dict(size=11, color=TEXT_2))
    fig.update_yaxes(title="|V| (p.u.)", gridcolor=GRID, zeroline=False, tickformat=".2f",
                     tickfont=dict(size=11, color=TEXT_2))
    return fig
