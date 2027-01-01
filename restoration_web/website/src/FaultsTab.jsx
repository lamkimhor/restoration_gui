// Tab 4: one row for each of the 32 faults. Click a column name to sort and a row to open it.
import { useState } from "react";
import { useServer } from "./api.js";
import { Sym, downloadCsv, lineList, lineName, volts } from "./format.jsx";

const COLUMNS = [
  // name for the CSV file, heading, value used for sorting
  ["Fault", "Fault", null],
  ["P_out (kW)", <><Sym v="P" sub="out" /> (kW)</>, (r) => r.P_out],
  ["Ties closed", "Ties closed", (r) => r.closed_ties.length],
  ["Lines opened", "Lines opened", (r) => r.opened_lines.length],
  ["Shed (kW)", <><Sym v="P" sub="shed" /> (kW)</>, (r) => r.P_shed],
  ["P_served (kW)", <><Sym v="P" sub="served" /> (kW)</>, (r) => r.P_served],
  ["V_min (p.u.)", <><Sym v="V" sub="min" /> (p.u.)</>, (r) => r.V_min],
  ["P_loss (kW)", <><Sym v="P" sub="loss" /> (kW)</>, (r) => r.P_loss],
];

export default function FaultsTab({ net, current, onPick }) {
  const { data, error } = useServer("/api/faults");
  const [sort, setSort] = useState({ column: 0, down: false });
  if (error) return <div className="notice bad">{error}</div>;
  if (!data) return <p className="waiting">Loading all faults…</p>;

  const value = COLUMNS[sort.column][2];
  const rows = value ? [...data].sort((a, b) => (value(a) - value(b)) * (sort.down ? -1 : 1)) : sort.down ? [...data].reverse() : data;
  const full = data.filter((r) => r.verdict === "fully").length;
  const save = () => downloadCsv("all_faults.csv", [
    [...COLUMNS.map((c) => c[0]), "V_min bus"],
    ...rows.map((r) => [lineName(r.id), r.P_out, lineList(r.closed_ties), lineList(r.opened_lines), r.P_shed.toFixed(0),
      r.P_served.toFixed(0), volts(r.V_min), r.P_loss.toFixed(2), r.V_min_bus])]);

  return (
    <section>
      <div className="heading">
        <h2>{full} of {data.length} faults can be fully restored</h2>
        <button className="plain" onClick={save}>Download CSV</button>
      </div>
      <p className="hint">Whole-bus load shedding. Click a fault to open it, or a column name to sort.</p>
      <div className="scroller">
        <table className="faults">
          <thead>
            <tr>{COLUMNS.map(([key, heading], i) => (
              <th key={key} aria-sort={sort.column === i ? (sort.down ? "descending" : "ascending") : undefined}>
                <button onClick={() => setSort({ column: i, down: sort.column === i && !sort.down })}>
                  {heading}<span aria-hidden="true">{sort.column === i ? (sort.down ? " ↓" : " ↑") : ""}</span>
                </button>
              </th>
            ))}</tr>
          </thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} className={r.id === current ? "current" : ""} onClick={() => onPick(r.id)}>
              <td><button className="link" onClick={(e) => { e.stopPropagation(); onPick(r.id); }}>{lineName(r.id)}</button></td>
              <td>{r.P_out.toFixed(0)}</td>
              <td>{lineList(r.closed_ties)}</td>
              <td>{lineList(r.opened_lines)}</td>
              <td>{r.P_shed.toFixed(0)}</td>
              <td><span className="withbar">{r.P_served.toFixed(0)}<i><i className={r.verdict} style={{ width: `${(100 * r.P_served) / net.total_kw}%` }} /></i></span></td>
              <td>{volts(r.V_min)} <small>bus {r.V_min_bus}</small></td>
              <td>{r.P_loss.toFixed(2)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}
