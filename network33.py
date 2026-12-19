"""IEEE 33-bus test feeder (case33bw) data, plus a small forward/backward sweep load flow.

Bus numbers here are 1-based, the same as in MATLAB, so "bus 30" means bus 30.
Python lists start at 0, so we keep everything in dictionaries keyed by bus number
to avoid the off-by-one trap.
"""
import warnings
from collections import deque

import numpy as np

V_BASE_KV = 12.66     # line-to-line base voltage
S_BASE_KVA = 1000.0   # per-unit power base

# Load at each bus: bus -> (P in kW, Q in kvar)
LOADS = {1: (0, 0), 2: (100, 60), 3: (90, 40), 4: (120, 80), 5: (60, 30), 6: (60, 20), 7: (200, 100),
         8: (200, 100), 9: (60, 20), 10: (60, 20), 11: (45, 30), 12: (60, 35), 13: (60, 35), 14: (120, 80),
         15: (60, 10), 16: (60, 20), 17: (60, 20), 18: (90, 40), 19: (90, 40), 20: (90, 40), 21: (90, 40),
         22: (90, 40), 23: (90, 50), 24: (420, 200), 25: (420, 200), 26: (60, 25), 27: (60, 25), 28: (60, 20),
         29: (120, 70), 30: (200, 600), 31: (150, 70), 32: (210, 100), 33: (60, 40)}

# Normally closed lines: (from, to, R in ohm, X in ohm)
LINES = [(1, 2, .0922, .0470), (2, 3, .4930, .2511), (3, 4, .3660, .1864), (4, 5, .3811, .1941),
         (5, 6, .8190, .7070), (6, 7, .1872, .6188), (7, 8, .7114, .2351), (8, 9, 1.0300, .7400),
         (9, 10, 1.0440, .7400), (10, 11, .1966, .0650), (11, 12, .3744, .1238), (12, 13, 1.4680, 1.1550),
         (13, 14, .5416, .7129), (14, 15, .5910, .5260), (15, 16, .7463, .5450), (16, 17, 1.2890, 1.7210),
         (17, 18, .7320, .5740), (2, 19, .1640, .1565), (19, 20, 1.5042, 1.3554), (20, 21, .4095, .4784),
         (21, 22, .7089, .9373), (3, 23, .4512, .3083), (23, 24, .8980, .7091), (24, 25, .8960, .7011),
         (6, 26, .2030, .1034), (26, 27, .2842, .1447), (27, 28, 1.0590, .9337), (28, 29, .8042, .7006),
         (29, 30, .5075, .2585), (30, 31, .9744, .9630), (31, 32, .3105, .3619), (32, 33, .3410, .5302)]

# Normally open tie lines
TIES = [(8, 21, 2.0, 2.0), (9, 15, 2.0, 2.0), (12, 22, 2.0, 2.0), (18, 33, 0.5, 0.5), (25, 29, 0.5, 0.5)]

N_BUS = 33
SOURCE = 1

# Where each bus is drawn on the diagram (x, y)
POS = {b: (b - 1, 0) for b in range(1, 19)}
POS.update({19: (1, 2), 20: (2, 2), 21: (3, 2), 22: (4, 2)})
POS.update({23: (2, -2), 24: (3, -2), 25: (4, -2)})
POS.update({b: (5 + b - 26, -4) for b in range(26, 34)})


def edge(a, b):
    """A line is the same line whichever way round you write it: (29, 30) == (30, 29)."""
    return (min(a, b), max(a, b))


def total_load_kw(buses=None):
    buses = LOADS.keys() if buses is None else buses
    return float(sum(LOADS[b][0] for b in buses))


def closed_lines(fault=None, closed_ties=(), opened_lines=()):
    """Return the set of lines that conduct, as (from, to) pairs."""
    lines = {edge(f, t) for f, t, _, _ in LINES}
    lines |= {edge(*e) for e in closed_ties}
    lines -= {edge(*e) for e in opened_lines}
    if fault is not None:
        lines.discard(edge(*fault))
    return lines


def energized(lines):
    """Breadth-first search from the substation (like BFS in your step 2)."""
    adj = {b: [] for b in LOADS}
    for a, b in lines:
        adj[a].append(b)
        adj[b].append(a)
    seen, queue = {SOURCE}, deque([SOURCE])
    while queue:
        bus = queue.popleft()
        for nb in adj[bus]:
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def fbs(lines, shed=(), tol=1e-10, max_iter=100, served=None):
    """Forward/backward sweep load flow.

    Returns (V, P_loss_kw): V is a numpy array of 33 voltages in p.u. (index 0 = bus 1),
    with 0 for buses that have no power. Shed buses keep their voltage but draw no load.
    served: optional {bus: fraction of load served, 0..1} for partial load shedding.
    Give either shed or served, not both.
    The energized part must be radial (a tree): FBS cannot solve a meshed network.
    """
    if shed and served is not None:
        raise ValueError("give either shed or served, not both")
    z_base = V_BASE_KV ** 2 / (S_BASE_KVA / 1000)
    rx = {edge(f, t): complex(r, x) / z_base for f, t, r, x in LINES + TIES}
    live = energized(lines)
    adj = {b: [] for b in live}
    n_live_lines = 0
    for a, b in lines:
        if a in live and b in live:
            adj[a].append(b)
            adj[b].append(a)
            n_live_lines += 1
    if n_live_lines != len(live) - 1:         # a tree with n buses has exactly n - 1 lines
        raise ValueError(f"network is not radial: {n_live_lines} closed lines for {len(live)} energized buses")
    order, parent = [SOURCE], {SOURCE: None}
    for bus in order:                      # BFS order: parents before children
        for nb in adj[bus]:
            if nb not in parent:
                parent[nb] = bus
                order.append(nb)
    frac = {b: (0.0 if b in shed else 1.0) for b in live}
    if served is not None:
        frac.update({b: served.get(b, 1.0) for b in live})
    s = {b: frac[b] * complex(*LOADS[b]) / S_BASE_KVA for b in live}
    v = {b: 1 + 0j for b in live}
    converged = False
    for _ in range(max_iter):
        i = {b: np.conj(s[b] / v[b]) for b in live}
        for b in reversed(order[1:]):      # backward sweep: add up currents
            i[parent[b]] += i[b]
        new = {SOURCE: 1 + 0j}
        for b in order[1:]:                # forward sweep: voltage drops
            new[b] = new[parent[b]] - rx[edge(b, parent[b])] * i[b]
        done = max(abs(new[b] - v[b]) for b in live) < tol
        v = new
        if done:
            converged = True
            break
    if not converged:
        warnings.warn(f"FBS did not converge in {max_iter} iterations")
    loss = sum(abs(i[b]) ** 2 * rx[edge(b, parent[b])].real for b in order[1:]) * S_BASE_KVA
    V = np.zeros(N_BUS)
    for b in live:
        V[b - 1] = abs(v[b])               # bus b goes in index b-1
    return V, float(loss)
