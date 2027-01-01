"""The Python server: it runs the restoration engine and answers the website.

Run (from this folder):  python -m uvicorn main:app --port 8000
Then open http://localhost:8000

The website asks for data at these addresses (an "API"):
  GET  /api/network            the feeder: buses, lines, ties and the assumptions
  GET  /api/fault/29/30        the full result for a fault on line 29-30
  GET  /api/faults             one short row for each of the 32 faults
  GET  /api/matlab             the same 32 faults, Python compared with MATLAB
  POST /api/matlab/upload      compare one MATLAB .mat file that the user picks
"""
import io
import math
import mimetypes
from functools import lru_cache
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

import drawing
import network33 as net
import python_engine as eng
import results_io

HERE = Path(__file__).resolve().parent
SAVED = HERE / "results" / "python"                      # whole-bus shedding, made by precompute_all.py
SAVED_PARTIAL = HERE / "results" / "partial"             # partial shedding, made by precompute_partial.py
ENGINE_FILES = [HERE / "python_engine.py", HERE / "network33.py"]
WEBSITE = HERE.parent / "website" / "dist"               # the built React website
# MATLAB results: first the live folder on the laptop, then the copy kept with this app
MATLAB_FOLDERS = [HERE.parent.parent / "matlab" / "results", HERE / "results" / "matlab"]
MAX_UPLOAD = 1_000_000                                   # bytes; a result file is about 2 kB

NORMAL_LINES = [net.edge(f, t) for f, t, _, _ in net.LINES]
app = FastAPI(title="Service restoration, IEEE 33-bus")
engine_lock = Lock()                                     # only one MILP runs at a time


# ------------------------------------------------------------------ solving
@lru_cache(maxsize=64)                                   # remember results, so the second click is instant
def solve(f, t, whole_bus=True):
    """Use the saved result if there is one, otherwise run the engine now."""
    path = (SAVED if whole_bus else SAVED_PARTIAL) / f"results_{f}_{t}.mat"
    if path.exists():
        return results_io.load_result(path)
    with engine_lock:
        return eng.restore_fault(f, t, whole_bus=whole_bus)


def check_line(f, t):
    """Return the line as (small bus, large bus), or answer "404 not found"."""
    line = net.edge(f, t)
    if line not in NORMAL_LINES:
        raise HTTPException(404, f"{f}-{t} is not a line of the IEEE 33-bus feeder")
    return line


def number(x):
    """JSON has no NaN, so "no value" is sent as null."""
    return None if x is None or math.isnan(x) else float(x)


def ids(pairs):
    return [drawing.line_id(a, b) for a, b in pairs]


def saved_results_are_old():
    """True if the engine was edited after the results were saved."""
    now = results_io.engine_hash(ENGINE_FILES)
    stamps = [folder / "engine_hash.txt" for folder in (SAVED, SAVED_PARTIAL)]
    return any(s.exists() and s.read_text().strip() != now for s in stamps)


def outcome(res):
    """Where the total load ends up, in kW, and the verdict in words."""
    total = net.total_load_kw()
    cut_off = net.total_load_kw(res["unserved_buses"])   # no switching can reach these buses
    never_lost = total - res["P_out"]
    restored = max(res["P_out"] - res["P_shed"] - cut_off, 0)
    if res["P_served"] < 0.5:
        verdict = "none"
    elif res["unserved_buses"] or res["P_shed"] > 0.5:
        verdict = "partly"
    else:
        verdict = "fully"
    return {"verdict": verdict, "never_lost": never_lost, "restored": restored, "shed": res["P_shed"],
            "cut_off": cut_off}


def summary(res):
    """The short version of a result: one row of a table."""
    return {"id": drawing.line_id(*res["fault"]), "P_out": res["P_out"], "P_served": res["P_served"],
            "P_shed": res["P_shed"], "closed_ties": ids(res["closed_ties"]),
            "opened_lines": ids(res["opened_lines"]), "shed_buses": [int(b) for b in res["shed_buses"]],
            "V_min": res["V_min"], "V_min_bus": res["V_min_bus"], "P_loss": res["P_loss"],
            "verdict": outcome(res)["verdict"]}


def compare(matlab):
    """Python and MATLAB side by side for one fault. "Same" = same plan and nearly equal numbers."""
    p, m = summary(solve(*check_line(*matlab["fault"]))), summary(matlab)
    same_plan = all(sorted(p[k]) == sorted(m[k]) for k in ("closed_ties", "opened_lines", "shed_buses"))
    dV, dP = m["V_min"] - p["V_min"], m["P_loss"] - p["P_loss"]
    same = same_plan and abs(dV) < 1e-4 and abs(dP) < 0.01 and abs(m["P_served"] - p["P_served"]) < 0.5
    return {"id": p["id"], "same": same, "python": p, "matlab": m, "dV_min": dV, "dP_loss": dP}


# ------------------------------------------------------------------ the API
@app.get("/api/network")
def get_network():
    return drawing.network_data() | {
        "V_limit": eng.V_MIN, "V_max": eng.V_MAX, "V_step": eng.V_STEP, "S_max_mva": eng.S_MAX_KVA / 1000,
        "switch_cost_kw": eng.SWITCH_COST_KW, "load_weight": eng.W_LOAD, "results_are_old": saved_results_are_old()}


@app.get("/api/fault/{f}/{t}")
def get_fault(f: int, t: int, partial: bool = False):
    f, t = check_line(f, t)
    try:
        res = solve(f, t, not partial)
    except RuntimeError as exc:
        raise HTTPException(500, f"The engine failed for fault {f}-{t}: {exc}")
    return summary(res) | {
        "partial": partial,
        "outcome": outcome(res),
        "dead_buses": [int(b) for b in res["dead_buses"]],
        "unserved_buses": [int(b) for b in res["unserved_buses"]],
        "candidate_ties": ids(eng.candidate_ties((f, t))),
        "P_loss_base": res["P_loss_base"], "P_loss_fault": res["P_loss_fault"],
        "rounds": [{"floor": number(a), "V_min": number(b)} for a, b in res["v_floor_rounds"]],
        "sequence": drawing.switching_sequence(res),
        "views": {v: drawing.network_view(res, v) for v in ("base", "faulted", "restored")},
        "warnings": res.get("warnings", []),
    }


@app.get("/api/faults")
def get_all_faults():
    return [summary(solve(f, t)) for f, t in NORMAL_LINES]


@app.get("/api/matlab")
def get_matlab():
    for folder in MATLAB_FOLDERS:
        files = results_io.list_result_files(folder) if folder.exists() else []
        if files:
            break
    rows, problems = [], []
    for path in files:
        try:
            rows.append(compare(results_io.load_result(path)))
        except Exception as exc:                         # a damaged file must not hide the good ones
            problems.append(f"{path.name}: {exc}")
    order = {drawing.line_id(*e): k for k, e in enumerate(NORMAL_LINES)}
    rows.sort(key=lambda r: order[r["id"]])
    return {"rows": rows, "problems": problems}


@app.post("/api/matlab/upload")
async def upload_matlab(request: Request, name: str = "results.mat"):
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "This file is too large to be a result file")
    try:
        return compare(results_io.load_result(io.BytesIO(bytes(data)), name))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"Could not read {name}: {exc}")


# Some Windows computers report .js files as plain text, and then the browser refuses to run them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

# Every other address is a file of the website. This must be the last line.
if WEBSITE.exists():
    app.mount("/", StaticFiles(directory=WEBSITE, html=True))
