// Tab 2: the four steps of the method, with the numbers of this fault.
import { Sym, busCount, kW, lineList, lineName, volts } from "./format.jsx";

export default function MethodTab({ net, res }) {
  return (
    <ol className="method">
      <li>
        <h2>Find the dead zone</h2>
        <p className="tool">Graph search (BFS)</p>
        <p>Without line {lineName(res.id)}, a search from bus 1 cannot reach <b>{busCount(res.dead_buses.length)}</b>.</p>
        <p>Buses {res.dead_buses.join(", ")}</p>
        <p className="equation"><Sym v="P" sub="out" /> = {kW(res.P_out)}</p>
      </li>
      <li>
        <h2>Find the candidate ties</h2>
        <p className="tool">Graph search (BFS)</p>
        <p>{res.candidate_ties.length
          ? <>These open ties connect the dead zone to the live network: <b>{lineList(res.candidate_ties)}</b>.</>
          : "No tie connects the dead zone to the live network."}</p>
        <p>The next step may also close other ties and open healthy lines to share the load.</p>
      </li>
      <li>
        <h2>Choose the switching plan</h2>
        <p className="tool">MILP with LinDistFlow</p>
        <p className="equation">max Σ <i>w<sub>i</sub> P<sub>i</sub> x<sub>i</sub></i> − <i>c</i><sub>sw</sub> · <i>N</i><sub>switch</sub></p>
        <dl className="plan">
          <dt>Close</dt><dd>{lineList(res.closed_ties)}</dd>
          <dt>Open</dt><dd>{lineList(res.opened_lines)}</dd>
          <dt>Shed</dt><dd>{res.shed_buses.length ? `bus ${res.shed_buses.join(", ")} (${kW(res.P_shed)})` : "none"}</dd>
        </dl>
        <p>Limits: radial network, power balance, voltage drop, {net.V_limit.toFixed(2)} ≤ <i>V</i> ≤ {net.V_max.toFixed(2)} p.u.
          and <Sym v="S" sub="max" /> = {net.S_max_mva} MVA. Here <i>w<sub>i</sub></i> = {net.load_weight} and <i>c</i><sub>sw</sub> = {net.switch_cost_kw} kW.</p>
      </li>
      <li>
        <h2>Check the real voltages</h2>
        <p className="tool">FBS load flow</p>
        <Rounds net={net} res={res} />
        <p>If <Sym v="V" sub="min" /> is below {net.V_limit.toFixed(2)} p.u., the voltage floor of the MILP rises by {net.V_step} p.u. and step 3 runs again.</p>
      </li>
    </ol>
  );
}

// One row for each time the MILP and the FBS check ran
export function Rounds({ net, res }) {
  if (!res.rounds.length) return <p>No rounds were needed.</p>;
  return (
    <div className="scroller">
      <table className="rounds">
        <thead><tr><th>Round</th><th>MILP floor</th><th>FBS <Sym v="V" sub="min" /></th><th>Result</th></tr></thead>
        <tbody>
          {res.rounds.map((r, i) => (
            <tr key={i}>
              <td>{i + 1}</td><td>{volts(r.floor)}</td><td>{volts(r.V_min)}</td>
              <td>{r.V_min == null ? "no solution" : r.V_min >= net.V_limit - 1e-6 ? "pass" : "too low"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
