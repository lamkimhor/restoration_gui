// Tab 3: the voltage profile, the power loss of each state, and the voltage table.
import VoltageChart from "./VoltageChart.jsx";
import { Sym, kW, volts } from "./format.jsx";

export default function VoltageTab({ net, res }) {
  const losses = [["Normal", res.P_loss_base], ["After the fault", res.P_loss_fault], ["Restored", res.P_loss]];
  const most = Math.max(...losses.map(([, v]) => v), 1);
  const { base, faulted, restored } = res.views;
  const cell = (v) => (v > 0 ? volts(v) : "no supply");
  return (
    <>
      <section>
        <h2>Voltage profile</h2>
        <VoltageChart net={net} res={res} />
      </section>
      <section className="losses">
        <h2>Power loss <Sym v="P" sub="loss" /></h2>
        {losses.map(([name, value]) => (
          <div key={name}><span>{name}</span><i><i style={{ width: `${(100 * value) / most}%` }} /></i><b>{kW(value, 2)}</b></div>
        ))}
      </section>
      <details>
        <summary>Voltage table</summary>
        <div className="scroller">
          <table>
            <thead><tr><th>Bus</th><th>Normal (p.u.)</th><th>After the fault (p.u.)</th><th>Restored (p.u.)</th></tr></thead>
            <tbody>{net.buses.map(({ bus }) => (
              <tr key={bus}><td>{bus}</td><td>{cell(base.V[bus - 1])}</td><td>{cell(faulted.V[bus - 1])}</td><td>{cell(restored.V[bus - 1])}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </>
  );
}
