"""Interactive Plotly figures for the GUI: the 33-bus network diagram and the voltage profile."""
from __future__ import annotations

import plotly.graph_objects as go

import network33 as net

# Status colours (state of a bus or line)
GOOD = "#12833a"        # energized
WARNING = "#fbb315"     # load shed
CRITICAL = "#d2322d"    # dead / fault
NEUTRAL = "#a3adba"     # open switch, line out of use
SOURCE = "#14202e"      # substation
SWITCH = "#4a5665"      # switch symbol (not operated)
OP_CLOSE = "#257de0"    # switch closed during restoration
OP_OPEN = "#d9540b"     # switch opened during restoration
# Series colours (curves on the voltage profile)
SERIES = {"base": "#257de0", "faulted": "#f47230", "restored": "#00b894"}
TEXT, TEXT_2, GRID = "#14202e", "#5a6675", "#e9edf2"
FONT = dict(family='"Source Sans", "Source Sans Pro", "Segoe UI", sans-serif', size=14, color=TEXT)
V_LIMIT = 0.90

# Where each bus is drawn (x, y). Each tie switch joins two buses that sit directly above each other
# (only tie 9-15 is a bracket), so no line crosses another one. This changes the drawing only.
_STEP = 12 / 7
POS = {b: (b - 1, 0) for b in range(1, 19)}
POS.update({19: (1, 1.7), 20: (4, 1.7), 21: (7, 1.7), 22: (11, 1.7)})
POS.update({b: (5 + (b - 26) * _STEP, -2.1) for b in range(26, 34)})
POS.update({23: (2, -3.8), 24: (6, -3.8), 25: (5 + 3 * _STEP, -3.8)})
TIE_DROP = -0.95        # how far tie 9-15 drops below the main feeder


def _base_layout(fig, height):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=10, b=10), font=FONT,
        paper_bgcolor="white", plot_bgcolor="white",
        hoverlabel=dict(bgcolor="white", bordercolor="#d0d5dd", font=dict(family=FONT["family"], size=13, color=TEXT)),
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


def _path(a, b):
    """Points of the drawn line from bus a to bus b, and the point where its switch sits."""
    (x1, y1), (x2, y2) = POS[a], POS[b]
    if {a, b} == {9, 15}:                  # the only tie between two buses of the same row
        return [x1, x1, x2, x2], [y1, TIE_DROP, TIE_DROP, y2], ((x1 + x2) / 2, TIE_DROP)
    return [x1, x2], [y1, y2], ((x1 + x2) / 2, (y1 + y2) / 2)


def _keep(**text):
    """Stop Plotly from fading the other points when one point is clicked."""
    look = dict(marker=dict(opacity=1))
    if text:
        look["textfont"] = text
    return dict(selected=look, unselected=look)


def draw_network(res: dict, view: str = "restored", candidates=()):
    """The 33-bus diagram. `candidates` = tie lines to highlight (used at step 2 of the method)."""
    st_ = network_state(res, view)
    fault = net.edge(*res["fault"])
    ties = {net.edge(f, t) for f, t, _, _ in net.TIES}
    candidates = {net.edge(*e) for e in candidates}
    v = {"base": res["V_base"], "faulted": res["V_fault"], "restored": res["V_rest"]}[view]

    step_no = {}                           # line -> number of its step in the switching sequence
    if view == "restored":
        step_no = {el: i for i, (action, el, _) in enumerate(_switching_steps(res), 1) if action != "Shed"}
    elif view == "faulted":
        step_no = {fault: 1}

    lines = {  # name -> [colour, width, dash, xs, ys]
        "Open tie": [NEUTRAL, 1.5, "dash", [], []],
        "Candidate tie": [OP_CLOSE, 3, "dash", [], []],
        "Opened line": [OP_OPEN, 2, "dot", [], []],
        "De-energized line": [CRITICAL, 2, "dot", [], []],
        "Energized line": [GOOD, 3, "solid", [], []],
        "Closed tie": [GOOD, 5, "solid", [], []],
    }
    switches = {  # name -> [marker symbol, colour, border, size, xs, ys]
        "Closed switch": ["square", SWITCH, "white", 9, [], []],
        "Open switch": ["square", "white", SWITCH, 9, [], []],
        "Switch closed by the plan": ["square", OP_CLOSE, "white", 15, [], []],
        "Switch opened by the plan": ["square", "white", OP_OPEN, 13, [], []],
    }
    badges, hit = [], {"x": [], "y": [], "text": [], "line": []}
    for f, t, r, x in net.LINES + net.TIES:
        e = net.edge(f, t)
        is_tie, closed = e in ties, e in st_["lines"]
        is_fault = e == fault and view != "base"
        xs, ys, (mx, my) = _path(f, t)
        if is_fault:
            name = "De-energized line"
        elif is_tie:
            name = "Closed tie" if closed else "Candidate tie" if e in candidates else "Open tie"
        elif not closed:
            name = "Opened line"
        else:
            name = "Energized line" if f in st_["live"] else "De-energized line"
        lines[name][3] += xs + [None]
        lines[name][4] += ys + [None]
        if not is_fault:                   # the fault mark takes the place of the switch symbol
            if e in step_no:
                kind = "Switch closed by the plan" if closed else "Switch opened by the plan"
            else:
                kind = "Closed switch" if closed else "Open switch"
            switches[kind][4].append(mx)
            switches[kind][5].append(my)
        if e in step_no:
            vertical = xs[0] == xs[-1]
            dx, dy = (0.45, 0) if vertical else (0, -0.45 if is_tie else 0.45)
            badges.append((mx + dx, my + dy, step_no[e], OP_CLOSE if closed else OP_OPEN))
        tip = [f"<b>{'Tie' if is_tie else 'Line'} {f}–{t}</b>" + (" · fault" if is_fault else f" · {name.lower()}"),
               f"Switch: normally {'open' if is_tie else 'closed'}, now {'closed' if closed else 'open'}"]
        if e in step_no:
            tip.append(f"Switching step {step_no[e]}")
        tip.append(f"R = {r} Ω, X = {x} Ω")
        if not is_tie and not is_fault:
            tip.append("<i>Click to put the fault here</i>")
        hit["x"].append(mx)
        hit["y"].append(my)
        hit["text"].append("<br>".join(tip))
        hit["line"].append("" if is_tie else f"{f}–{t}")

    fig = go.Figure()
    for name, (color, width, dash, xs, ys) in lines.items():
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=name, hoverinfo="skip",
                                     line=dict(color=color, width=width, dash=dash)))
    for name, (symbol, color, border, size, xs, ys) in switches.items():
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=name, hoverinfo="skip",
                                     marker=dict(symbol=symbol, size=size, color=color,
                                                 line=dict(color=border, width=1 if border == "white" else 2)),
                                     **_keep()))
    if view != "base":
        _, _, (mx, my) = _path(*fault)
        fig.add_trace(go.Scatter(x=[mx], y=[my], mode="markers", name="Fault", hoverinfo="skip",
                                 marker=dict(symbol="x", size=17, color=CRITICAL, line=dict(color="white", width=2)),
                                 **_keep()))

    looks = {  # bus state -> (name, fill, border, text colour); dead buses are hollow, not only red
        "live": ("Energized bus", GOOD, "white", "white"),
        "dead": ("Dead bus", "white", CRITICAL, CRITICAL),
        "shed": ("Load shed", WARNING, "white", SOURCE)}
    for key, (name, fill, border, ink) in looks.items():
        buses = [b for b in net.LOADS if st_["state"][b] == key and b != net.SOURCE]
        if not buses:
            continue
        text = []
        for b in buses:
            p, q = net.LOADS[b]
            vt = f"{v[b - 1]:.4f} p.u." if v[b - 1] > 0 else "no supply"
            text.append(f"<b>Bus {b}</b> · {name.lower()}<br>Load {p} kW / {q} kvar<br>|V| = {vt}")
        fig.add_trace(go.Scatter(
            x=[POS[b][0] for b in buses], y=[POS[b][1] for b in buses], mode="markers+text", name=name,
            marker=dict(size=25, color=fill, line=dict(color=border, width=2)),
            text=[f"<b>{b}</b>" for b in buses], textfont=dict(color=ink, size=12),
            hovertext=text, hoverinfo="text", **_keep(color=ink)))
    sx, sy = POS[net.SOURCE]
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", name="Substation",
                             marker=dict(symbol="square", size=28, color=SOURCE, line=dict(color="white", width=2)),
                             text=["<b>1</b>"], textfont=dict(color="white", size=12),
                             hovertext=["<b>Bus 1 · Substation</b><br>12.66 kV, V = 1.00 p.u."], hoverinfo="text",
                             **_keep(color="white")))
    if badges:
        bx, by, num, color = zip(*badges)
        fig.add_trace(go.Scatter(x=bx, y=by, mode="markers+text", showlegend=False, hoverinfo="skip",
                                 marker=dict(size=20, color=color, line=dict(color="white", width=1)),
                                 text=[f"<b>{n}</b>" for n in num], textfont=dict(color="white", size=12),
                                 **_keep(color="white")))
    # invisible, larger targets on top of every switch: they carry the hover text and the click
    fig.add_trace(go.Scatter(x=hit["x"], y=hit["y"], mode="markers", showlegend=False, customdata=hit["line"],
                             marker=dict(size=24, color="rgba(0,0,0,0)"), hovertext=hit["text"], hoverinfo="text",
                             **_keep()))

    _base_layout(fig, 500)
    fig.update_xaxes(visible=False, range=[-0.7, 17.7], fixedrange=True)
    fig.update_yaxes(visible=False, range=[-4.3, 2.2], fixedrange=True)
    fig.update_layout(legend=dict(y=-0.02, yanchor="top", itemclick=False, itemdoubleclick=False),
                      margin=dict(l=0, r=0, t=0, b=70), dragmode=False, hovermode="closest")
    return fig


def voltage_profile(res: dict, show=("base", "faulted", "restored")):
    """Voltage at every bus. Dead buses (V = 0) have no point: a dotted line crosses them.

    The points are joined in bus-number order, also from one branch to the next (18 to 19, 22 to 23,
    25 to 26). Those three joins are only a visual guide: the two buses are not neighbours.
    """
    branches = [("Main feeder", 1, 18), ("19–22", 19, 22), ("23–25", 23, 25), ("26–33", 26, 33)]
    buses = list(range(1, net.N_BUS + 1))
    names = {"base": ("V_base", "Base case"), "faulted": ("V_fault", "After fault"),
             "restored": ("V_rest", "After restoration")}
    fig = go.Figure()
    dotted_in_legend = False
    for key in show:
        var, label = names[key]
        live = [b for b in buses if res[var][b - 1] > 0]
        for a, b in zip(live, live[1:]):   # a and b: one live bus and the next live bus
            if b - a > 1:                  # there are dead buses between them
                fig.add_trace(go.Scatter(x=[a, b], y=[res[var][a - 1], res[var][b - 1]], mode="lines",
                                         name="No supply between these buses", hoverinfo="skip",
                                         showlegend=not dotted_in_legend, legendrank=2000,
                                         line=dict(color=SERIES[key], width=2, dash="dot")))
                dotted_in_legend = True
        y = [res[var][b - 1] if res[var][b - 1] > 0 else None for b in buses]
        fig.add_trace(go.Scatter(x=buses, y=y, name=label, mode="lines+markers", connectgaps=False,
                                 line=dict(color=SERIES[key], width=2),
                                 marker=dict(size=8, color=SERIES[key], line=dict(color="white", width=2)),
                                 hovertemplate=label + ": %{y:.4f} p.u.<extra></extra>"))
    for name, first, last in branches:
        if first > 1:
            fig.add_vline(x=first - 0.5, line=dict(color="#cfd6df", width=1))
        fig.add_annotation(x=(first + last) / 2, y=1, yref="paper", yanchor="bottom", text=name, showarrow=False,
                           font=dict(color=TEXT_2, size=12))
    fig.add_hline(y=V_LIMIT, line=dict(color=CRITICAL, width=1.5, dash="dash"))
    fig.add_annotation(x=0.6, y=V_LIMIT, text="Lower limit 0.90 p.u.", showarrow=False,
                       xanchor="left", yanchor="top", font=dict(color=CRITICAL, size=12))
    if "restored" in show and res["V_min"] > 0:
        fig.add_annotation(x=res["V_min_bus"], y=res["V_min"], ay=30,
                           ax=-60 if res["V_min_bus"] > 30 else 60 if res["V_min_bus"] < 4 else 0,
                           text=f"V<sub>min</sub> = {res['V_min']:.4f} p.u. (bus {res['V_min_bus']})",
                           arrowhead=0, arrowcolor=TEXT_2, font=dict(size=13, color=TEXT),
                           bgcolor="white", bordercolor="#d0d5dd", borderpad=3)
    lowest = min([V_LIMIT] + [x for key in show for x in res[names[key][0]] if x > 0])
    _base_layout(fig, 440)
    fig.update_layout(hovermode="x unified", margin=dict(t=64, l=60, b=50), legend=dict(y=1.08), dragmode=False)
    fig.update_xaxes(title=dict(text="Bus", font=dict(size=13)), tickmode="linear", dtick=1, range=[0.4, net.N_BUS + 0.6], showgrid=False,
                     linecolor="#d0d5dd", tickfont=dict(size=11, color=TEXT_2))
    fig.update_yaxes(title=dict(text="|V| (p.u.)", font=dict(size=13)), gridcolor=GRID,
                     range=[lowest - 0.016, 1.006], zeroline=False, tickformat=".2f",
                     tickfont=dict(size=11, color=TEXT_2))
    return fig
