// The whole page: header, result, tabs. It remembers what the user chose and asks the server for the result.
import { useEffect, useState } from "react";
import { useServer } from "./api.js";
import { lineName } from "./format.jsx";
import Summary from "./Summary.jsx";
import NetworkTab from "./NetworkTab.jsx";
import MethodTab from "./MethodTab.jsx";
import VoltageTab from "./VoltageTab.jsx";
import FaultsTab from "./FaultsTab.jsx";
import MatlabTab from "./MatlabTab.jsx";
import Presentation from "./Presentation.jsx";

const TABS = { network: "Network", method: "Method", voltage: "Voltage", faults: "All faults", matlab: "MATLAB check" };

// The choice is kept in the address, for example  http://localhost:8000/#29-30/voltage
// so a link opens the same page and the Back button of the browser works.
function readAddress() {
  const [line, tab, mode] = window.location.hash.slice(1).split("/");
  return { line: /^\d+-\d+$/.test(line) ? line : "29-30", tab: TABS[tab] || tab === "present" ? tab : "network",
    partial: mode === "partial" };
}

export default function App() {
  const [choice, setChoice] = useState(readAddress);
  const { line, tab, partial } = choice;

  useEffect(() => {
    const onChange = () => setChoice(readAddress());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  // go({ line: "6-7" }) changes the line and keeps the rest of the address
  const go = (change) => {
    const next = { ...choice, ...change };
    window.location.hash = `${next.line}/${next.tab}${next.partial ? "/partial" : ""}`;
  };

  const network = useServer("/api/network");
  const fault = useServer(`/api/fault/${line.replace("-", "/")}${partial ? "?partial=true" : ""}`);
  const error = network.error || fault.error;
  const ready = network.data && fault.data;

  if (tab === "present" && ready) {
    return <Presentation key={line} net={network.data} res={fault.data} onClose={() => go({ tab: "network" })} />;
  }

  return (
    <>
      <header>
        <div className="wrap bar">
          <div className="brand">
            <strong>Service restoration</strong>
            <span>IEEE 33-bus feeder, 12.66 kV</span>
          </div>
          {network.data && (
            <div className="controls">
              <FaultPicker lines={network.data.lines.filter((l) => !l.tie)} line={line} onPick={(id) => go({ line: id })} />
              <label className="field">
                Load shedding
                <select id="shedding" value={partial ? "partial" : "whole"}
                  onChange={(e) => go({ partial: e.target.value === "partial" })}>
                  <option value="whole">Whole bus</option>
                  <option value="partial">Partial (0–100 %)</option>
                </select>
              </label>
              <button className="present" onClick={() => go({ tab: "present" })}>Present</button>
            </div>
          )}
        </div>
      </header>

      <main className="wrap">
        {error && (
          <div className="notice bad" role="alert">
            {error} {line !== "29-30" && !network.error && <button className="link" onClick={() => go({ line: "29-30" })}>Open fault 29–30</button>}
          </div>
        )}
        {!error && !ready && <p className="waiting">Asking the Python server for the result…</p>}
        {ready && (
          <div className={fault.loading ? "busy" : ""} aria-busy={fault.loading}>
            {fault.loading && <div className="working" role="status">Solving fault {lineName(line)}…</div>}
            <Summary net={network.data} res={fault.data} />
            {network.data.results_are_old && (
              <div className="notice warn">The engine files have changed since the results were saved. Run <code>python precompute_all.py</code> and <code>python precompute_partial.py</code> in the server folder, then restart the server.</div>
            )}
            {fault.data.warnings.map((w) => <div key={w} className="notice warn">Engine note: {w}</div>)}
            <nav className="tabs" aria-label="Views">
              {Object.entries(TABS).map(([key, name]) => (
                <button key={key} aria-current={key === tab ? "page" : undefined} onClick={() => go({ tab: key })}>{name}</button>
              ))}
            </nav>
            {tab === "network" && <NetworkTab net={network.data} res={fault.data} onPick={(id) => go({ line: id })} />}
            {tab === "method" && <MethodTab net={network.data} res={fault.data} />}
            {tab === "voltage" && <VoltageTab net={network.data} res={fault.data} />}
            {tab === "faults" && <FaultsTab net={network.data} current={line} onPick={(id) => go({ line: id, tab: "network" })} />}
            {tab === "matlab" && <MatlabTab current={line} onPick={(id) => go({ line: id })} />}
          </div>
        )}
      </main>
    </>
  );
}

// The box with all 32 lines, and the arrows to go to the line before or after
function FaultPicker({ lines, line, onPick }) {
  const ids = lines.map((l) => l.id);
  const at = ids.indexOf(line);
  return (
    <div className="field">
      <label htmlFor="fault-line">Faulted line</label>
      <div className="picker">
        <button aria-label="Previous line" disabled={at <= 0} onClick={() => onPick(ids[at - 1])}>‹</button>
        <select id="fault-line" value={at < 0 ? "" : line} onChange={(e) => onPick(e.target.value)}>
          {at < 0 && <option value="">Choose</option>}
          {ids.map((id) => <option key={id} value={id}>{lineName(id)}</option>)}
        </select>
        <button aria-label="Next line" disabled={at === ids.length - 1} onClick={() => onPick(ids[at + 1])}>›</button>
      </div>
    </div>
  );
}
