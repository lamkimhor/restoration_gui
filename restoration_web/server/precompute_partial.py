"""Solve all 32 faults with PARTIAL load shedding and save them in results/partial.

Run:  python precompute_partial.py      (can take several minutes)

precompute_all.py does the same for whole-bus shedding. With both folders saved, the website is instant.
"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import network33 as net
import python_engine
import results_io

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "partial"


def solve_and_save(line):
    f, t = line
    res = python_engine.restore_fault(f, t, whole_bus=False)
    results_io.save_result(res, OUT / f"results_{f}_{t}.mat")
    notes = "".join(f"\n    note: {w}" for w in res["warnings"])
    return f"fault {f}-{t}: P_served = {res['P_served']:.1f} kW, V_min = {res['V_min']:.4f} p.u. ({res['solve_time_s']:.0f} s){notes}"


if __name__ == "__main__":                       # Windows needs this line when several processes are used
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:          # 4 faults at the same time
        for text in pool.map(solve_and_save, [line[:2] for line in net.LINES]):
            print(text, flush=True)
    (OUT / "engine_hash.txt").write_text(
        results_io.engine_hash([HERE / "python_engine.py", HERE / "network33.py"]))
