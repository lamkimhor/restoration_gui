// Tab 5: the Python results beside the results of the MATLAB program.
import { useState } from "react";
import { uploadMatlabFile, useServer } from "./api.js";
import { Sym, downloadCsv, lineList, lineName, signed, volts } from "./format.jsx";

export default function MatlabTab({ current, onPick }) {
  const { data, error } = useServer("/api/matlab");
  const [uploads, setUploads] = useState({ rows: [], problems: [] });
  if (error) return <div className="notice bad">{error}</div>;
  if (!data) return <p className="waiting">Comparing the results…</p>;

  const same = data.rows.filter((r) => r.same).length;
  const one = data.rows.find((r) => r.id === current);

  async function readFiles(event) {
    const files = [...event.target.files];
    event.target.value = ""; // so the same file can be chosen again
    const rows = [], problems = [];
    for (const file of files) {
      try { rows.push(await uploadMatlabFile(file)); } catch (e) { problems.push(e.message); }
    }
    setUploads({ rows, problems });
  }
  const save = () => downloadCsv("python_vs_matlab.csv", [
    ["Fault", "Same", "Ties closed (Python)", "Ties closed (MATLAB)", "Lines opened (Python)", "Lines opened (MATLAB)",
      "P_served Python (kW)", "P_served MATLAB (kW)", "V_min Python (p.u.)", "V_min MATLAB (p.u.)", "P_loss Python (kW)", "P_loss MATLAB (kW)"],
    ...data.rows.map(({ id, same: ok, python: p, matlab: m }) => [lineName(id), ok ? "yes" : "no", lineList(p.closed_ties), lineList(m.closed_ties),
      lineList(p.opened_lines), lineList(m.opened_lines), p.P_served.toFixed(0), m.P_served.toFixed(0),
      volts(p.V_min), volts(m.V_min), p.P_loss.toFixed(2), m.P_loss.toFixed(2)])]);

  return (
    <>
      <section>
        <div className="heading">
          <h2>{data.rows.length ? `${same} of ${data.rows.length} faults give the same result in MATLAB and Python` : "No MATLAB results yet"}</h2>
          {data.rows.length > 0 && <button className="plain" onClick={save}>Download CSV</button>}
        </div>
        {!data.rows.length && <p>In MATLAB, run <code>run_all_faults</code> in the matlab folder, then reload this page.</p>}
        {data.problems.map((p) => <div key={p} className="notice bad">{p}</div>)}
        {one && <SideBySide row={one} />}
        {data.rows.length > 0 && !one && <p>There is no MATLAB result for fault {lineName(current)}.</p>}
      </section>
      {data.rows.length > 0 && (
        <section>
          <h2>All faults</h2>
          <Comparison rows={data.rows} current={current} onPick={onPick} />
          <p className="hint">Δ = MATLAB − Python. “Same” means the same ties, lines and shed buses,
            |Δ<Sym v="V" sub="min" />| &lt; 0.0001 p.u. and |Δ<Sym v="P" sub="loss" />| &lt; 0.01 kW. Both use whole-bus shedding.</p>
        </section>
      )}
      <section>
        <h2>Compare your own MATLAB file</h2>
        <p>Choose one or more <code>results_f_t.mat</code> files.</p>
        <input id="matlab-files" aria-label="MATLAB result files" type="file" accept=".mat" multiple onChange={readFiles} />
        {uploads.problems.map((p) => <div key={p} className="notice bad">{p}</div>)}
        {uploads.rows.length > 0 && <Comparison rows={uploads.rows} current={current} onPick={onPick} />}
      </section>
    </>
  );
}

function SideBySide({ row }) {
  const { python: p, matlab: m } = row;
  const lines = [
    ["Ties closed", (r) => lineList(r.closed_ties)],
    ["Lines opened", (r) => lineList(r.opened_lines)],
    ["Buses shed", (r) => r.shed_buses.join(", ") || "none"],
    [<Sym v="P" sub="served" />, (r) => `${r.P_served.toFixed(0)} kW`],
    [<Sym v="V" sub="min" />, (r) => `${volts(r.V_min)} p.u. at bus ${r.V_min_bus}`],
    [<Sym v="P" sub="loss" />, (r) => `${r.P_loss.toFixed(2)} kW`],
  ];
  return (
    <div className="scroller">
      <table className="sides">
        <thead><tr><th>Fault {lineName(row.id)}</th><th>Python</th><th>MATLAB</th></tr></thead>
        <tbody>{lines.map(([name, show], i) => <tr key={i}><th>{name}</th><td>{show(p)}</td><td>{show(m)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

function Comparison({ rows, current, onPick }) {
  return (
    <div className="scroller">
      <table>
        <thead>
          <tr><th>Fault</th><th>Result</th><th><Sym v="V" sub="min" /> Python</th><th><Sym v="V" sub="min" /> MATLAB</th><th>Δ<Sym v="V" sub="min" /></th>
            <th><Sym v="P" sub="loss" /> Python</th><th><Sym v="P" sub="loss" /> MATLAB</th><th>Δ<Sym v="P" sub="loss" /></th></tr>
        </thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id} className={r.id === current ? "current" : ""}>
            <td><button className="link" onClick={() => onPick(r.id)}>{lineName(r.id)}</button></td>
            <td className={r.same ? "same" : "different"}>{r.same ? "✓ same" : "✕ different"}</td>
            <td>{volts(r.python.V_min)}</td><td>{volts(r.matlab.V_min)}</td><td>{signed(r.dV_min, 4)}</td>
            <td>{r.python.P_loss.toFixed(2)}</td><td>{r.matlab.P_loss.toFixed(2)}</td><td>{signed(r.dP_loss, 2)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}
