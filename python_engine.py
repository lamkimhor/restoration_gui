"""Python copy of the restoration engine: Graph (BFS) -> MILP (LinDistFlow) -> FBS check.

Used when MATLAB is not available. It follows the same method and assumptions as the
MATLAB code:
  * load weights w_i = 1, S_max = 6 MVA, switching penalty 1 kW per operation
  * voltage limits 0.90-1.10 p.u.
  * if several switching plans are equally good for the MILP, FBS is run on each and the plan with the
    highest V_min (then lowest P_loss) is kept; equal-kW shed sets are split by the highest voltages
  * if the FBS check gives V < 0.90 p.u., raise the MILP voltage floor by 0.0025 p.u. and solve again

Every line (and every tie) is treated as switchable, as in the usual case33bw studies.
Load shedding is whole-bus by default (x_i binary); set whole_bus=False to allow 0-100 %.

restore_fault(f, t) returns the same dictionary as results_io.load_result().
"""
from __future__ import annotations

import time
import warnings

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, lil_matrix, vstack

import network33 as net

W_LOAD = 1.0            # load weight w_i
S_MAX_KVA = 6000.0      # S_max = 6 MVA
SWITCH_COST_KW = 1.0    # penalty per switching operation
V_MIN, V_MAX = 0.90, 1.10
V_STEP = 0.0025         # how much to raise the MILP voltage floor each time FBS fails
MAX_ROUNDS = 40
MAX_PLANS = 30          # most equally good switching plans compared with FBS
WHOLE_BUS_SHED = True  # True: a bus is either fully served or fully shed (matches the MATLAB results)


def dead_zone(fault):
    """Step 1 (Graph): buses that lose power when the faulted line is removed (BFS from bus 1)."""
    return sorted(set(net.LOADS) - net.energized(net.closed_lines(fault)))


def candidate_ties(fault):
    """Step 2: tie lines with one end in the dead zone and the other end still energized."""
    live = net.energized(net.closed_lines(fault))
    dead = set(net.LOADS) - live
    return [net.edge(a, b) for a, b, _, _ in net.TIES
            if (a in dead and b in live) or (b in dead and a in live)]


def _solve_milp(fault, v_floor, whole_bus=WHOLE_BUS_SHED):
    """Step 2-3 (MILP, LinDistFlow): choose line states and load pickup.

    Variables, for each usable line k: y_k (0/1 closed), P_k, Q_k (signed flow from->to, p.u.),
    F_k (fictitious flow that forces a connected tree). For each reachable bus i: x_i (served
    fraction) and U_i = V_i^2.
    """
    fault = net.edge(*fault)
    all_lines = [(net.edge(f, t), r, x, True) for f, t, r, x in net.LINES] + \
                [(net.edge(f, t), r, x, False) for f, t, r, x in net.TIES]
    lines = [l for l in all_lines if l[0] != fault]
    # Buses that can be reached at all once the fault is removed (all switches closed)
    reach = net.energized({l[0] for l in lines})
    lines = [l for l in lines if l[0][0] in reach and l[0][1] in reach]
    buses = sorted(reach)
    nb, nl = len(buses), len(lines)
    bi = {b: k for k, b in enumerate(buses)}
    z_base = net.V_BASE_KV ** 2 / (net.S_BASE_KVA / 1000)
    S = net.S_BASE_KVA
    p_load = np.array([net.LOADS[b][0] / S for b in buses])
    q_load = np.array([net.LOADS[b][1] / S for b in buses])
    smax = S_MAX_KVA / S
    M_flow = smax
    M_volt = V_MAX ** 2 - v_floor ** 2 + 0.5
    M_tree = nb - 1

    # variable index helpers
    iy = lambda k: k
    iP = lambda k: nl + k
    iQ = lambda k: 2 * nl + k
    iF = lambda k: 3 * nl + k
    ix = lambda i: 4 * nl + i
    iU = lambda i: 4 * nl + nb + i
    nv = 4 * nl + 2 * nb

    # objective (kW): minimise  -sum w P_i x_i  + cost * (#opened normal lines + #closed ties)
    c = np.zeros(nv)
    const = 0.0
    for k, (_, _, _, normal) in enumerate(lines):
        if normal:
            c[iy(k)] = -SWITCH_COST_KW      # opening costs: cost*(1 - y)
            const += SWITCH_COST_KW
        else:
            c[iy(k)] = SWITCH_COST_KW
    for i, b in enumerate(buses):
        c[ix(i)] = -W_LOAD * net.LOADS[b][0]

    lb = np.full(nv, -np.inf)
    ub = np.full(nv, np.inf)
    lb[:nl], ub[:nl] = 0, 1
    for k in range(nl):
        lb[iP(k)], ub[iP(k)] = -smax, smax
        lb[iQ(k)], ub[iQ(k)] = -smax, smax
        lb[iF(k)], ub[iF(k)] = -M_tree, M_tree
    for i, b in enumerate(buses):
        lb[ix(i)], ub[ix(i)] = 0, 1
        lb[iU(i)], ub[iU(i)] = v_floor ** 2, V_MAX ** 2
    src = bi[net.SOURCE]
    lb[ix(src)] = ub[ix(src)] = 1
    lb[iU(src)] = ub[iU(src)] = 1.0

    lo, hi = [], []
    A = lil_matrix((8 * nl + 3 * nb + 8, nv))
    r = 0

    def add(coefs, l, h):
        nonlocal r
        for j, v in coefs:
            A[r, j] += v
        lo.append(l)
        hi.append(h)
        r += 1

    # radial: (number of closed lines) = (number of buses) - 1
    add([(iy(k), 1) for k in range(nl)], nb - 1, nb - 1)
    # power balance (LinDistFlow, losses ignored) and fictitious-flow connectivity at every bus
    for i, b in enumerate(buses):
        if b == net.SOURCE:
            continue
        cp, cq, cf = [], [], []
        for k, ((f, t), _, _, _) in enumerate(lines):
            if t == b:
                cp.append((iP(k), 1)); cq.append((iQ(k), 1)); cf.append((iF(k), 1))
            elif f == b:
                cp.append((iP(k), -1)); cq.append((iQ(k), -1)); cf.append((iF(k), -1))
        add(cp + [(ix(i), -p_load[i])], 0, 0)       # P in - P out = P_load * x
        add(cq + [(ix(i), -q_load[i])], 0, 0)
        add(cf, 1, 1)                                # every bus consumes 1 unit of fictitious flow
    for k, ((f, t), rr, xx, _) in enumerate(lines):
        # flows only on closed lines: |P| <= M y, |Q| <= M y, |F| <= M y
        for idx, M in ((iP(k), M_flow), (iQ(k), M_flow), (iF(k), M_tree)):
            add([(idx, 1), (iy(k), -M)], -np.inf, 0)
            add([(idx, -1), (iy(k), -M)], -np.inf, 0)
        # voltage drop: U_f - U_t - 2(r P + x Q) = 0 when closed (big-M when open)
        rp, xp = rr / z_base, xx / z_base
        coefs = [(iU(bi[f]), 1), (iU(bi[t]), -1), (iP(k), -2 * rp), (iQ(k), -2 * xp)]
        add(coefs + [(iy(k), M_volt)], -np.inf, M_volt)
        add([(j, -v) for j, v in coefs] + [(iy(k), M_volt)], -np.inf, M_volt)
    # S_max at the substation: octagon approximation of P^2 + Q^2 <= S_max^2
    out = [(k, 1 if lines[k][0][0] == net.SOURCE else -1) for k in range(nl) if net.SOURCE in lines[k][0]]
    sp = [(iP(k), s) for k, s in out]
    sq = [(iQ(k), s) for k, s in out]
    add(sp + sq, -np.inf, np.sqrt(2) * smax)
    add(sp + [(j, -v) for j, v in sq], -np.inf, np.sqrt(2) * smax)
    add(sp, -np.inf, smax)

    A = A[:r].tocsr()
    integrality = np.zeros(nv)
    integrality[:nl] = 1
    if whole_bus:
        integrality[ix(0):ix(0) + nb] = 1   # x_i binary
    lo, hi = np.array(lo, float), np.array(hi, float)
    opts = {"time_limit": 120, "mip_rel_gap": 1e-9}

    def run(A_, lo_, hi_, c_, lb_=lb, ub_=ub):
        sol = milp(c_, constraints=LinearConstraint(A_, lo_, hi_), bounds=Bounds(lb_, ub_),
                   integrality=integrality, options=opts)
        # status 0 = optimal, 1 = stopped at the time/iteration limit, 2 = infeasible, ...
        if sol.status == 1 and sol.x is not None:
            warnings.warn("MILP stopped at its time limit: the plan may not be optimal")
        return sol.x if sol.status in (0, 1) else None

    # 1) best objective (load served, switching penalty)
    z = run(A, lo, hi, c)
    if z is None:
        return []
    obj = float(c @ z)

    # 2) every switching plan y with the same objective ("no-good cut" removes each plan found)
    cap = csr_matrix(c.reshape(1, -1))
    A2, lo2, hi2 = vstack([A, cap]).tocsr(), np.r_[lo, -np.inf], np.r_[hi, obj + 0.5]
    ys = []
    while z is not None and len(ys) < MAX_PLANS:
        y = np.round(z[:nl])
        ys.append(y)
        cut = np.zeros(nv)
        cut[:nl] = 2 * y - 1                 # sum(y over closed) - sum(y over open) <= #closed - 1
        A2 = vstack([A2, csr_matrix(cut.reshape(1, -1))]).tocsr()
        lo2, hi2 = np.r_[lo2, -np.inf], np.r_[hi2, y.sum() - 1]
        z = run(A2, lo2, hi2, c)
    if z is not None:
        warnings.warn(f"more than {MAX_PLANS} equally good switching plans; only the first {MAX_PLANS} "
                      "were compared")

    # 3) for each plan fix y, keep the best objective, and pick the load pick-up x with the
    #    highest LinDistFlow voltages (max sum U_i). This makes x unique when equal-kW shed sets tie.
    cU = np.zeros(nv)
    cU[iU(0):iU(0) + nb] = -1
    A3, lo3, hi3 = vstack([A, cap]).tocsr(), np.r_[lo, -np.inf], np.r_[hi, obj + 1e-4]
    plans = []
    for y in ys:
        lb3, ub3 = lb.copy(), ub.copy()
        lb3[:nl] = ub3[:nl] = y
        z = run(A3, lo3, hi3, cU, lb3, ub3)
        if z is None:
            continue
        closed = {lines[k][0] for k in range(nl) if y[k] > 0.5}
        served = {b: float(np.clip(z[ix(i)], 0, 1)) for i, b in enumerate(buses)}
        plans.append((closed, served))
    return plans


def _pick_plan(plans):
    """Step 4 (FBS) for every equally good plan: highest V_min, then lowest P_loss, then fewest/smallest ties."""
    best = None
    for closed, served in plans:
        V, loss = net.fbs(closed, served=served)
        vmin = float(V[V > 0].min())
        key = (-round(vmin, 6), round(loss, 6), sorted(closed))
        if best is None or key < best[0]:
            best = (key, closed, served, V, loss, vmin)
    return best[1:]


def restore_fault(f: int, t: int, whole_bus: bool = WHOLE_BUS_SHED) -> dict:
    """Run the whole method for a fault on line f-t and return the GUI result dictionary."""
    t0 = time.perf_counter()
    fault = net.edge(f, t)
    normal = {net.edge(a, b) for a, b, _, _ in net.LINES}
    if fault not in normal:
        raise ValueError(f"{f}-{t} is not a line of case33bw")
    V_base, P_loss_base = net.fbs(net.closed_lines())
    faulted = net.closed_lines(fault)
    V_fault, P_loss_fault = net.fbs(faulted)
    dead = dead_zone(fault)

    v_floor = V_MIN
    rounds = []
    best = None
    with warnings.catch_warnings(record=True) as notes:   # collect solver warnings for the GUI
        warnings.simplefilter("always")
        for _ in range(MAX_ROUNDS):
            plans = _solve_milp(fault, v_floor, whole_bus)
            if not plans:
                rounds.append((v_floor, None))
                break
            closed, served, V, loss, vmin = _pick_plan(plans)
            rounds.append((v_floor, vmin))
            best = (closed, served, V, loss)
            if vmin >= V_MIN - 1e-6:
                break
            v_floor = round(v_floor + V_STEP, 6)
    if best is None:
        raise RuntimeError("MILP found no solution")
    closed, served, V_rest, P_loss = best
    messages = list(dict.fromkeys(str(w.message) for w in notes))   # unique, in order
    if rounds[-1][1] is None:
        messages.append(f"MILP became infeasible at voltage floor {rounds[-1][0]:.4f} p.u.; "
                        "the last feasible plan is shown")
    if V_rest[V_rest > 0].min() < V_MIN - 1e-6:
        messages.append(f"V_min = {V_rest[V_rest > 0].min():.4f} p.u. is below the {V_MIN:.2f} p.u. limit")
    for m in messages:
        warnings.warn(m)

    reach = net.energized(net.closed_lines(fault, closed_ties=[(a, b) for a, b, _, _ in net.TIES]))
    ties = {net.edge(a, b) for a, b, _, _ in net.TIES}
    closed_ties = sorted(e for e in ties if e in closed)
    opened_lines = sorted(e for e in normal if e not in closed and e != fault and e[0] in reach and e[1] in reach)
    live = net.energized(closed)
    # buses that no switching can reach (e.g. fault on line 1-2) stay without power
    unserved = sorted(b for b in net.LOADS if b not in live)
    served = {b: served.get(b, 0.0) for b in live}
    shed_kw = {b: net.LOADS[b][0] * (1 - served[b]) for b in live if net.LOADS[b][0] > 0}
    shed_buses = sorted(b for b, kw in shed_kw.items() if kw > 0.5)
    P_shed = float(sum(shed_kw[b] for b in shed_buses))
    P_served = net.total_load_kw(live) - P_shed

    live_idx = np.where(V_rest > 0)[0]
    i = live_idx[np.argmin(V_rest[live_idx])]
    return {
        "name": f"python results_{f}_{t}",
        "engine": "Python (Graph + MILP + FBS)",
        "fault": (f, t),
        "V_base": V_base, "V_fault": V_fault, "V_rest": V_rest,
        "closed_ties": closed_ties, "opened_lines": opened_lines, "shed_buses": shed_buses,
        "shed_kw": {b: round(shed_kw[b], 1) for b in shed_buses},
        "unserved_buses": unserved, "dead_buses": dead, "candidate_ties": candidate_ties(fault), "P_out": net.total_load_kw(dead),
        "P_served": P_served, "P_shed": P_shed,
        "P_loss": P_loss, "P_loss_fault": P_loss_fault, "P_loss_base": P_loss_base,
        "V_min": float(V_rest[i]), "V_min_bus": int(i + 1),
        "v_floor_rounds": rounds, "is_sample": False, "warnings": messages,
        "solve_time_s": time.perf_counter() - t0,
    }


if __name__ == "__main__":
    import sys
    f, t = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (29, 30)
    res = restore_fault(f, t)
    for k in ("dead_buses", "P_out", "closed_ties", "opened_lines", "shed_kw", "P_served", "V_min", "V_min_bus",
              "P_loss", "P_loss_fault", "v_floor_rounds", "solve_time_s"):
        print(f"{k:15} {res[k]}")
