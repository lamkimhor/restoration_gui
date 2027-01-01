"""Turn one engine result into what the website draws: line states, bus states and the switching order.

There is no optimization here. The website (React) only draws what this file returns, so every
number and every decision stays in Python.
"""
import network33 as net

# Where each bus is drawn (x, y). Each tie switch joins two buses that sit directly above each other
# (only tie 9-15 is a bracket), so no line crosses another one. This changes the drawing only.
_STEP = 12 / 7
POS = {b: (b - 1, 0) for b in range(1, 19)}
POS.update({19: (1, 1.7), 20: (4, 1.7), 21: (7, 1.7), 22: (11, 1.7)})
POS.update({b: (5 + (b - 26) * _STEP, -2.1) for b in range(26, 34)})
POS.update({23: (2, -3.8), 24: (6, -3.8), 25: (5 + 3 * _STEP, -3.8)})

TIES = {net.edge(f, t) for f, t, _, _ in net.TIES}


def line_id(a, b):
    """(30, 29) -> "29-30". The website uses this text as the name of a line."""
    a, b = net.edge(a, b)
    return f"{a}-{b}"


def network_data():
    """The fixed data of the feeder: buses, lines and ties."""
    return {
        "buses": [{"bus": b, "P": net.LOADS[b][0], "Q": net.LOADS[b][1], "x": POS[b][0], "y": POS[b][1]}
                  for b in sorted(net.LOADS)],
        "lines": [{"id": line_id(f, t), "from": f, "to": t, "R": r, "X": x, "tie": net.edge(f, t) in TIES}
                  for f, t, r, x in net.LINES + net.TIES],
        "total_kw": net.total_load_kw(),
    }


def switching_sequence(res):
    """The switching steps in the order an operator does them.

    1. isolate the fault, 2. open lines (so no loop is made), 3. disconnect the loads to shed,
    4. close the tie switches.
    """
    steps = [("Open", res["fault"], "isolate the fault")]
    steps += [("Open", e, "keep the feeder radial") for e in res["opened_lines"]]
    steps += [("Shed", b, f"{res['shed_kw'].get(b, 0):.0f} kW, voltage limit") for b in res["shed_buses"]]
    steps += [("Close", e, "re-energize the dead zone") for e in res["closed_ties"]]
    rows = []
    for number, (action, what, why) in enumerate(steps, 1):
        if action == "Shed":
            rows.append({"step": number, "action": action, "bus": what, "line": None,
                         "text": f"Shed bus {what} load", "why": why})
        else:
            kind = "tie" if net.edge(*what) in TIES else "line"
            rows.append({"step": number, "action": action, "bus": None, "line": line_id(*what),
                         "text": f"{action} {kind} {line_id(*what)}", "why": why})
    return rows


def network_view(res, view):
    """State of every line and every bus for view = "base", "faulted" or "restored"."""
    fault = net.edge(*res["fault"])
    if view == "base":
        closed, shed, V = net.closed_lines(), [], res["V_base"]
    elif view == "faulted":
        closed, shed, V = net.closed_lines(fault), [], res["V_fault"]
    else:
        closed = net.closed_lines(fault, res["closed_ties"], res["opened_lines"])
        shed, V = res["shed_buses"], res["V_rest"]
    live = net.energized(closed)

    lines = {}
    for f, t, _, _ in net.LINES + net.TIES:
        e = net.edge(f, t)
        if e == fault and view != "base":
            state = "fault"
        elif e in TIES:
            state = "tie_closed" if e in closed else "tie_open"
        elif e not in closed:
            state = "opened"
        else:
            state = "live" if f in live else "dead"
        lines[line_id(f, t)] = state
    buses = {b: "shed" if b in shed else "live" if b in live else "dead" for b in net.LOADS}
    return {"lines": lines, "buses": buses, "V": [float(v) for v in V]}
