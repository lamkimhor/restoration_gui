// The result in one look: the verdict, where the load went, and the four key numbers.
import { Sym, busCount, kW, lineName, volts } from "./format.jsx";

const VERDICT = {
  fully: "is fully restored",
  partly: "is partly restored",
  none: "cannot be restored",
};

export default function Summary({ net, res }) {
  const o = res.outcome;
  const reasons = [];
  if (res.shed_buses.length) reasons.push(`${busCount(res.shed_buses.length)} ${res.partial ? "reduced" : "switched off"} to keep the voltage above ${net.V_limit.toFixed(2)} p.u.`);
  if (res.unserved_buses.length) reasons.push(`${busCount(res.unserved_buses.length)} cannot be reached by any switch`);
  const change = res.P_loss - res.P_loss_base;
  const operations = res.closed_ties.length + res.opened_lines.length;
  const onlySource = res.verdict === "none";

  return (
    <section className="summary">
      <div className="result">
        <div>
          <h1>Fault {lineName(res.id)} {VERDICT[res.verdict]}</h1>
          <p>{reasons.join(", and ") || "Every bus has power again"}</p>
        </div>
        <div className="where"><LoadBar total={net.total_kw} outcome={o} /></div>
      </div>
      <dl className="figures">
        <Figure name={<>Load served <Sym v="P" sub="served" /></>} value={res.P_served.toFixed(0)} unit="kW"
          note={`${((100 * res.P_served) / net.total_kw).toFixed(1)} % of ${kW(net.total_kw)}`} />
        <Figure name={<>Load lost by the fault <Sym v="P" sub="out" /></>} value={res.P_out.toFixed(0)} unit="kW"
          note={`${busCount(res.dead_buses.length)}, ${((100 * o.restored) / res.P_out).toFixed(0)} % restored`} />
        <Figure name={<>Lowest voltage <Sym v="V" sub="min" /></>} value={volts(res.V_min)} unit="p.u."
          note={onlySource ? "substation only" : `bus ${res.V_min_bus}, ${res.V_min >= net.V_limit - 1e-6 ? "within the limit" : "below the limit"}`} />
        <Figure name={<>Power loss <Sym v="P" sub="loss" /></>} value={res.P_loss.toFixed(2)} unit="kW"
          note={`${Math.abs(change).toFixed(2)} kW ${change < 0 ? "less" : "more"} than normal`} />
        <Figure name="Switching operations" value={operations} unit="" note="besides isolating the fault" />
      </dl>
    </section>
  );
}

function Figure({ name, value, unit, note }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd><b>{value}</b> {unit}<small>{note}</small></dd>
    </div>
  );
}

export function LoadBar({ total, outcome }) {
  const parts = [
    ["kept", "Never lost", outcome.never_lost],
    ["restored", "Restored", outcome.restored],
    ["shed", "Shed", outcome.shed],
    ["cut", "Cannot be reached", outcome.cut_off],
  ].filter(([, , value]) => value > 0.5);
  return (
    <>
      <div className="loadbar" aria-hidden="true">
        {parts.map(([key, , value]) => <i key={key} className={key} style={{ width: `${(100 * value) / total}%` }} />)}
      </div>
      <ul className="key">
        {parts.map(([key, name, value]) => <li key={key}><i className={key} />{name} <b>{kW(value)}</b></li>)}
      </ul>
    </>
  );
}
