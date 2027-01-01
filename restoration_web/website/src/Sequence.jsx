// The numbered list of switching steps. Shed buses share one row, for example "4–11".
import { kW } from "./format.jsx";

export default function Sequence({ res }) {
  const sheds = res.sequence.filter((s) => s.action === "Shed");
  const rows = [];
  for (const s of res.sequence) {
    if (s.action !== "Shed" || sheds.length === 1) {
      const text = s.text.replace(/(\d)-(\d)/, "$1–$2");
      rows.push({ number: s.step, action: s.action, text: res.partial ? text.replace("Shed", "Reduce") : text, why: s.why });
    } else if (s === sheds[0]) {
      rows.push({ number: `${s.step}–${sheds.at(-1).step}`, action: "Shed",
        text: `${res.partial ? "Reduce" : "Shed"} buses ${res.shed_buses.join(", ")}`, why: `${kW(res.P_shed)} in total, voltage limit` });
    }
  }
  return (
    <ol className="sequence">
      {rows.map((r) => (
        <li key={r.number}><span className={`number ${r.action}`}>{r.number}</span><div><b>{r.text}</b><small>{r.why}</small></div></li>
      ))}
    </ol>
  );
}
