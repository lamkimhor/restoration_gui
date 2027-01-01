# Service Restoration GUI: IEEE 33-bus (pure Python)

Put a fault on **any line** of the IEEE 33-bus feeder (case33bw). The app then shows each step of the restoration method and the key results. Everything runs in Python, so MATLAB is not needed.

**Method** (the same as the MATLAB prototype):
1. **Graph (BFS):** remove the faulted line, search from bus 1 and find the dead zone and $P_\text{out}$.
2. **Candidate ties:** find the tie lines that link the dead zone to the live network.
3. **MILP (LinDistFlow):** choose which lines to open or close and which loads to shed. The solver is SciPy `milp`, which uses HiGHS. The model has:
   - Objective: maximize $\sum_i w_i P_i x_i - c_\text{sw} \cdot N_\text{switch}$
   - Radial network: $\sum y = N_\text{bus} - 1$, plus a fictitious flow that keeps every bus connected
   - Power balance, the voltage drop $U_i - U_j = 2(rP + xQ)$ with big-M terms, and $S_\text{max}$ at the substation
4. **FBS check:** run a forward/backward sweep load flow on the chosen network. If $V_\text{min} < 0.90$ p.u., raise the MILP voltage floor by 0.0025 p.u. and solve again.

**Assumptions:** $w_i = 1$, $S_\text{max} = 6$ MVA, switching penalty 1 kW per operation, and $0.90 \le V \le 1.10$ p.u. Every line is switchable. By default a bus is either fully served or fully shed, and the sidebar has an option for partial shedding. You can change these values at the top of `python_engine.py`.

## Check against the MATLAB prototype

| Fault | | Ties closed | Lines opened | Shed | $P_\text{served}$ | $V_\text{min}$ | $P_\text{loss}$ |
|---|---|---|---|---|---|---|---|
| 29–30 | MATLAB | 18–33, 12–22 | 11–12 | bus 30 (200 kW) | 3515 kW | 0.9050 @ 30 | 125.80 kW |
| 29–30 | Python | 18–33, 12–22 | 11–12 | bus 30 (200 kW) | 3515 kW | 0.9050 @ 30 | 125.80 kW |
| 6–7 | table | 12–22 | none | 0 | 3715 kW | 0.926 @ 18 | 168.2 kW |
| 6–7 | Python | 12–22 | none | 0 | 3715 kW | 0.9263 @ 18 | 168.20 kW |
| 2–3 | table | 8–21, 12–22, 18–33 | 8–9, 31–32 | 1130 kW | 2585 kW | 0.901 @ 24 | 188.5 kW |
| 2–3 | Python | 8–21, 12–22, 18–33 | 8–9, 31–32 | 1130 kW | 2585 kW | 0.9002 @ 24 | 189.30 kW |

For 2–3, the switching plan and the shed amount are the same. The small gaps in $V_\text{min}$ and $P_\text{loss}$ come from the choice of which buses to shed: several choices give the same 1130 kW.

## Files

```
restoration_gui/
├── app.py              the Streamlit page (run this)
├── python_engine.py    BFS → candidate ties → MILP → FBS loop (restore_fault(f, t))
├── network33.py        case33bw data, BFS and the FBS load flow
├── plotting.py         interactive network diagram + voltage profile (Plotly)
├── .streamlit/         theme settings (clean light theme)
├── results_io.py       saves and loads results as .mat (also reads a MATLAB .mat to compare)
├── precompute_all.py   solves all 32 faults once, so the GUI responds instantly
├── results/python/     32 precomputed results + summary.csv
├── tests/              pytest checks (36 tests)
└── requirements.txt
```

## Setup (Windows, about 15 min)

1. Install **Python 3.11** from python.org. In the installer, tick **"Add python.exe to PATH"**.
2. Install **VS Code** and its **Python** extension, then open this folder in VS Code (*File → Open Folder*).
3. Open a terminal in VS Code (*Terminal → New Terminal*) and run:
   ```bash
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   You should now see `(.venv)` at the start of the prompt. Activate it again every time you open a new terminal.
4. Run the app:
   ```bash
   streamlit run app.py
   ```
   Your browser opens at http://localhost:8501. To stop the app, press **Ctrl+C** in the terminal.

Other useful commands:
- `python precompute_all.py` solves all 32 faults again. Run it after you change an assumption.
- `python python_engine.py 29 30` prints the result for one fault in the terminal.
- `pytest` runs the checks.

## Using the app

If you already installed the packages, run `pip install plotly` once, because the new charts use Plotly.


- **Sidebar:** pick the faulted line (any of the 32 lines). The shedding mode and the assumptions are under *Advanced settings*. You can also click the switch in the middle of a line on the diagram, or tick a row in the *All faults* tab.
- **Result summary:** the outcome (fully restored, partly restored or cannot be restored), $P_\text{served}$, and one bar that splits the total load into never lost, restored and shed. Beside it: $P_\text{out}$, $V_\text{min}$ (with its bus), $P_\text{loss}$ and the number of switching operations.
- **Network diagram:** base, faulted or restored view. Green buses are energized, hollow red buses are dead and yellow buses are shed. A closed tie is a thick green line, an open tie is a dashed line, and a line that was opened is dotted.
- **Step panels:** the dead zone, the candidate ties, the switching plan and the FBS voltage-floor iterations.
- **Voltage profile:** the base, faulted and restored curves, with the 0.90 p.u. limit.
- **Compare all 32 faults:** a summary table you can download as CSV.
- **Presentation mode:** a toggle in the sidebar. *Next* goes through base case → fault → candidate ties → switching plan → FBS check.
- **Tabs:** Network, Method steps, Voltage profile, All faults, and Compare with MATLAB.

## Python for a MATLAB user

| MATLAB | Python |
|---|---|
| `V(30)` (the first element is `V(1)`) | `V[29]` (the first element is `V[0]`) |
| `V(2:5)` | `V[1:5]` (the end index is not included) |
| `[m, i] = min(V)` | `i = V.argmin(); m = V[i]`, which is bus `i + 1` |
| `for k = 1:33 ... end` | `for k in range(1, 34):` (an indented block) |
| `s.field` | `d["field"]` |
| `intlinprog(f, intcon, A, b, Aeq, beq, lb, ub)` | `scipy.optimize.milp(c, integrality=..., constraints=..., bounds=...)` |

The code keeps **bus numbers 1–33** everywhere. It only uses `bus - 1` when it reads a voltage array.

## Put it online (Streamlit Community Cloud)

This folder is ready to be a GitHub repository: `.gitignore` leaves out `.venv`, `__pycache__`
and `.pytest_cache`, the Python results are in `results/python/` and a copy of the MATLAB results
is in `results/matlab/`, so the online app opens instantly and the "Compare with MATLAB" tab works.

1. Upload this `restoration_gui` folder to a GitHub repository (GitHub Desktop: *Add local repository*).
2. At https://share.streamlit.io choose *Create app*, pick the repository, branch `main`,
   main file `app.py`, and Python 3.12 under *Advanced settings*.
3. After you change the engine, run `python precompute_all.py`, then commit and push again.
