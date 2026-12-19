"""Run the Python engine for a fault on every line and save results/python/results_f_t.mat.

Run:  python precompute_all.py      (takes about 30-60 s)

After this, the GUI shows any fault instantly. It also writes results/python/summary.csv.
"""
from pathlib import Path

import pandas as pd

import results_io as ml
import network33 as net
import python_engine

OUT = Path(__file__).resolve().parent / "results" / "python"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for f, t, _, _ in net.LINES:
        res = python_engine.restore_fault(f, t)
        ml.save_result(res, OUT / f"results_{f}_{t}.mat")
        rows.append({"fault": f"{f}-{t}", "P_out_kW": res["P_out"], "P_served_kW": round(res["P_served"]),
                     "P_shed_kW": round(res["P_shed"]),
                     "ties_closed": " ".join(f"{a}-{b}" for a, b in res["closed_ties"]),
                     "lines_opened": " ".join(f"{a}-{b}" for a, b in res["opened_lines"]),
                     "V_min_pu": round(res["V_min"], 4), "V_min_bus": res["V_min_bus"],
                     "P_loss_kW": round(res["P_loss"], 2)})
        print(f"fault {f}-{t}: P_served = {res['P_served']:.0f} kW, V_min = {res['V_min']:.4f} p.u. "
              f"({res['solve_time_s']:.1f} s)")
        for w in res["warnings"]:
            print(f"    note: {w}")
    pd.DataFrame(rows).to_csv(OUT / "summary.csv", index=False)
    here = Path(__file__).resolve().parent
    (OUT / "engine_hash.txt").write_text(ml.engine_hash([here / "python_engine.py", here / "network33.py"]))
    print(f"Saved {len(rows)} files in {OUT}")


if __name__ == "__main__":
    main()
