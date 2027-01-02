"""Save and load restoration results as .mat files.

Used to (1) cache the Python engine's results in results/python/ so the GUI is instant, and
(2) optionally compare with a results .mat file from your MATLAB prototype.
Both give the same Python dictionary as python_engine.restore_fault().

MATLAB vs Python reminder: MATLAB counts from 1 and Python counts from 0.
V_rest(30) in MATLAB is V_rest[29] in Python. We keep bus NUMBERS (1..33) everywhere
and only subtract 1 when we index a voltage array.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from scipy.io import loadmat

import network33 as net

REQUIRED = ["V_base", "V_fault", "V_rest", "closed_ties", "opened_lines", "shed_buses", "P_served", "P_loss"]
OPTIONAL = ["fault", "dead_buses", "unserved_buses", "P_out", "P_shed", "shed_kw", "P_loss_fault", "P_loss_base",
            "v_floor_rounds", "engine", "is_sample"]


# ----------------------------------------------------------------- helpers
def _vector(x) -> np.ndarray:
    """Any MATLAB vector (row, column or scalar) -> flat numpy array."""
    return np.atleast_1d(np.asarray(x, dtype=float).squeeze())


def _pairs(x) -> list[tuple[int, int]]:
    """N x 2 MATLAB matrix of bus pairs -> list of (from, to) tuples of ints."""
    arr = np.asarray(x, dtype=float)
    if arr.size == 0:
        return []
    arr = arr.reshape(-1, 2)
    return [(int(a), int(b)) for a, b in arr]


def _buses(x) -> list[int]:
    arr = np.asarray(x, dtype=float)
    return [] if arr.size == 0 else [int(b) for b in arr.ravel()]


def _scalar(x) -> float:
    return float(np.asarray(x, dtype=float).ravel()[0])


def normalize(raw: dict, name: str = "") -> dict:
    """Turn raw MATLAB variables into clean Python values and fill in anything optional."""
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise ValueError(f"{name or 'result'} is missing: {', '.join(missing)}")
    res = {
        "name": name,
        "V_base": _vector(raw["V_base"]),
        "V_fault": _vector(raw["V_fault"]),
        "V_rest": _vector(raw["V_rest"]),
        "closed_ties": _pairs(raw["closed_ties"]),
        "opened_lines": _pairs(raw["opened_lines"]),
        "shed_buses": _buses(raw["shed_buses"]),
        "P_served": _scalar(raw["P_served"]),
        "P_loss": _scalar(raw["P_loss"]),
        "is_sample": bool(_scalar(raw["is_sample"])) if "is_sample" in raw else False,
        "warnings": [],
    }
    for key in ("V_base", "V_fault", "V_rest"):
        if res[key].size != net.N_BUS:
            raise ValueError(f"{key} has {res[key].size} values, expected {net.N_BUS}")

    # Fault line: from the file, or from the file name results_f_t.mat
    if "fault" in raw:
        res["fault"] = tuple(int(b) for b in _vector(raw["fault"])[:2])
    else:
        parts = Path(name).stem.split("_")
        try:
            res["fault"] = (int(parts[-2]), int(parts[-1]))
        except (ValueError, IndexError):
            raise ValueError("No 'fault' variable and the file name is not results_f_t.mat")

    # Dead buses after the fault: from the file, or worked out with BFS
    if "dead_buses" in raw:
        res["dead_buses"] = _buses(raw["dead_buses"])
    else:
        res["dead_buses"] = sorted(set(net.LOADS) - net.energized(net.closed_lines(res["fault"])))

    res["P_out"] = _scalar(raw["P_out"]) if "P_out" in raw else net.total_load_kw(res["dead_buses"])
    res["P_loss_fault"] = _scalar(raw["P_loss_fault"]) if "P_loss_fault" in raw else None
    res["P_loss_base"] = _scalar(raw["P_loss_base"]) if "P_loss_base" in raw else None

    restored = net.closed_lines(res["fault"], res["closed_ties"], res["opened_lines"])
    live_buses = net.energized(restored)
    res["unserved_buses"] = _buses(raw["unserved_buses"]) if "unserved_buses" in raw else \
        sorted(set(net.LOADS) - live_buses)
    # shed = load on energized buses that is not served (buses no switching can reach are not "shed")
    res["P_shed"] = _scalar(raw["P_shed"]) if "P_shed" in raw else \
        net.total_load_kw() - net.total_load_kw(res["unserved_buses"]) - res["P_served"]
    if "shed_kw" in raw and np.asarray(raw["shed_kw"]).size:
        res["shed_kw"] = {int(b): float(kw) for b, kw in np.asarray(raw["shed_kw"], dtype=float).reshape(-1, 2)}
    else:
        res["shed_kw"] = {b: float(net.LOADS[b][0]) for b in res["shed_buses"]}
    if "v_floor_rounds" in raw and np.asarray(raw["v_floor_rounds"]).size:
        res["v_floor_rounds"] = [tuple(map(float, r)) for r in np.asarray(raw["v_floor_rounds"],
                                                                          dtype=float).reshape(-1, 2)]
    else:
        res["v_floor_rounds"] = []
    res["engine"] = str(np.asarray(raw["engine"]).squeeze()) if "engine" in raw else "MATLAB"

    v = res["V_rest"]
    live = np.where(v > 0)[0]
    i = live[np.argmin(v[live])]
    res["V_min"] = float(v[i])
    res["V_min_bus"] = int(i + 1)          # index i -> bus number i + 1
    return res


# ------------------------------------------------------------- file mode
def save_result(res: dict, path) -> None:
    """Save a result dictionary as a .mat file with the same variable names MATLAB uses."""
    from scipy.io import savemat
    out = {
        "fault": np.array([res["fault"]], dtype=float),
        "V_base": np.asarray(res["V_base"]).reshape(-1, 1), "V_fault": np.asarray(res["V_fault"]).reshape(-1, 1),
        "V_rest": np.asarray(res["V_rest"]).reshape(-1, 1),
        "closed_ties": np.array(res["closed_ties"], dtype=float).reshape(-1, 2),
        "opened_lines": np.array(res["opened_lines"], dtype=float).reshape(-1, 2),
        "shed_buses": np.array(res["shed_buses"], dtype=float).reshape(1, -1),
        "shed_kw": np.array(sorted(res.get("shed_kw", {}).items()), dtype=float).reshape(-1, 2),
        "dead_buses": np.array(res["dead_buses"], dtype=float).reshape(1, -1),
        "unserved_buses": np.array(res.get("unserved_buses", []), dtype=float).reshape(1, -1),
        "v_floor_rounds": np.array([(a, np.nan if b is None else b) for a, b in res.get("v_floor_rounds", [])],
                                   dtype=float).reshape(-1, 2),
        "engine": res.get("engine", "Python"),
    }
    for k in ("P_out", "P_served", "P_shed", "P_loss", "P_loss_fault", "P_loss_base"):
        if res.get(k) is not None:
            out[k] = float(res[k])
    savemat(path, out)


def load_result(source, name: str | None = None) -> dict:
    """Read a .mat file. `source` can be a path or an uploaded file (bytes-like)."""
    if isinstance(source, (str, Path)):
        name = name or Path(source).name
        raw = loadmat(source)
    else:
        raw = loadmat(io.BytesIO(source.read() if hasattr(source, "read") else source))
    raw = {k: v for k, v in raw.items() if not k.startswith("__")}
    if len(raw) == 1 and isinstance(next(iter(raw.values())), np.ndarray) \
            and next(iter(raw.values())).dtype.names:
        # The file holds one struct (e.g. save('x.mat','res')): unpack its fields
        struct = next(iter(raw.values()))[0, 0]
        raw = {f: struct[f] for f in struct.dtype.names}
    return normalize(raw, name or "uploaded.mat")


def engine_hash(files) -> str:
    """Fingerprint of the engine source files (ignores Windows/Linux line endings)."""
    import hashlib
    h = hashlib.sha256()
    for f in files:
        h.update(Path(f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def list_result_files(folder: str | Path) -> list[Path]:
    folder = Path(folder)
    files = sorted(folder.glob("results_*_*.mat"))
    return sorted(files, key=lambda p: [int(s) if s.isdigit() else s for s in p.stem.split("_")])
