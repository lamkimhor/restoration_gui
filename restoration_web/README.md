# Service restoration website (React + Python server)

This app replaces the Streamlit screen. The engine is the same: `python_engine.py` and `network33.py` are exact copies, so the results do not change.

## Start the app

Double-click **`start_app.bat`**. The first time, it installs FastAPI. Then the browser opens http://localhost:8000. Close the black window to stop the app.

You can also start it in a terminal:

```
cd restoration_web\server
..\..\.venv\Scripts\activate
pip install fastapi uvicorn
python -m uvicorn main:app --port 8000
```

You do not need Node.js to run the app. You need it only to change the website.

## How it works

```
Browser (React)  -- asks: /api/fault/29/30 -->  Python server (FastAPI)  -->  engine: BFS, MILP, FBS
                 <-- answer: numbers (JSON) --
```

- **Python does all the calculations.** The server sends the switching plan, the voltages, and the state of every line and bus.
- **React only draws the page.** There is no optimization and no load flow in JavaScript.

If you know MATLAB App Designer: React is the app window, and the server is the function that the button callback calls.

## Files

| File | What it does |
|---|---|
| `server/main.py` | The server: the list of addresses that the website can ask |
| `server/drawing.py` | Turns a result into line states, bus states and the switching sequence |
| `server/python_engine.py`, `network33.py` | The engine (unchanged) |
| `server/results_io.py`, `precompute_all.py` | Save and load results (unchanged) |
| `server/precompute_partial.py` | Saves the 32 results for partial load shedding |
| `server/results/` | Saved results: `python` (whole bus), `partial`, `matlab` |
| `website/src/App.jsx` | The page: header, result and tabs |
| `website/src/FaultPicker.jsx` | The box that changes the faulted line |
| `website/src/Diagram.jsx` | The network diagram |
| `website/src/VoltageChart.jsx` | The voltage profile |
| `website/src/*Tab.jsx` | One file for each tab |
| `website/src/Presentation.jsx` | Presentation mode (arrow keys and Esc work) |
| `website/src/style.css` | Colours and layout |
| `website/dist/` | The finished website that the server sends to the browser. Do not edit it. |

## Change something

- **Engine:** edit it in `server/`, run `python precompute_all.py` and `python precompute_partial.py`, then restart the server.
- **Website:** install Node.js (LTS) from nodejs.org. In `website/`, run `npm install` once. Run `npm run dev` to see your changes live at http://localhost:5173 while the server is running. Run `npm run build` to update `dist/`.

## Check the results

In `server/`, run `pip install pytest networkx httpx pandas` once, then:

- `pytest tests/test_server.py -m "not slow"` runs the quick checks. They include the comparison of all 32 faults with MATLAB.
- `pytest` also solves all 32 faults again with the engine and compares them with what the website shows. This takes several minutes.
