// Presentation mode: the method one step at a time, large enough for a projector.
// Use the buttons, or the arrow keys and Esc on the keyboard. The fault can be changed at any step.
import { useEffect, useState } from "react";
import Diagram from "./Diagram.jsx";
import Sequence from "./Sequence.jsx";
import VoltageChart from "./VoltageChart.jsx";
import FaultPicker from "./FaultPicker.jsx";
import { LoadBar } from "./Summary.jsx";
import { Rounds } from "./MethodTab.jsx";
import { busCount, kW, lineList, lineName, volts } from "./format.jsx";

const STEPS = ["Normal operation", "Fault and dead zone", "Candidate ties", "Switching plan", "Voltage check"];

export default function Presentation({ net, res, line, onPick, onClose }) {
  const [step, setStep] = useState(0);
  const last = STEPS.length - 1;

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.tagName === "SELECT") return; // these keys belong to the fault box now
      if (e.key === "ArrowRight" || e.key === "PageDown") setStep((s) => Math.min(s + 1, last));
      if (e.key === "ArrowLeft" || e.key === "PageUp") setStep((s) => Math.max(s - 1, 0));
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const plan = [
    res.closed_ties.length && `closes ${lineList(res.closed_ties)}`,
    res.opened_lines.length && `opens ${lineList(res.opened_lines)}`,
    res.shed_buses.length && `sheds ${kW(res.P_shed)}`,
  ].filter(Boolean);
  const text = [
    "Every bus gets power from the substation at bus 1. All five ties are open.",
    `The fault on line ${lineName(res.id)} is isolated. The search from bus 1 cannot reach ${busCount(res.dead_buses.length)}, so ${kW(res.P_out)} is lost.`,
    res.candidate_ties.length
      ? `These open ties connect the dead zone to the live network: ${lineList(res.candidate_ties)}.`
      : "No tie connects the dead zone to the live network.",
    plan.length ? `The MILP ${plan.join(", ")}.` : "The MILP finds no useful switching operation.",
    res.verdict === "none"
      ? "Only the substation has voltage. This fault cannot be restored by switching."
      : `The load flow gives a lowest voltage of ${volts(res.V_min)} p.u. at bus ${res.V_min_bus}. The network serves ${kW(res.P_served)} of ${kW(net.total_kw)}.`,
  ][step];
  const view = step === 0 ? "base" : step < 3 ? "faulted" : "restored";

  return (
    <div className="presentation">
      <header>
        <div className="wrap bar">
          <ol className="steps">
            {STEPS.map((name, i) => (
              <li key={name}><button aria-current={i === step ? "step" : undefined} className={i < step ? "done" : ""} onClick={() => setStep(i)}>{name}</button></li>
            ))}
          </ol>
          <FaultPicker net={net} line={line} onPick={onPick} releaseKeys />
          <button className="present" onClick={onClose}>Close</button>
        </div>
      </header>
      <main className="wrap">
        <div className="say">
          <div><h1>{step === 0 ? STEPS[0] : `Fault ${lineName(res.id)}: ${STEPS[step].toLowerCase()}`}</h1><p aria-live="polite">{text}</p></div>
          <div className="moves">
            <button className="plain" disabled={step === 0} onClick={() => setStep(step - 1)}>Back</button>
            <button className="main" disabled={step === last} onClick={() => setStep(step + 1)}>Next</button>
          </div>
        </div>
        <div className={step >= 3 ? "split" : ""}>
          <section><Diagram net={net} res={res} view={view} candidates={step === 2 ? res.candidate_ties : []} onPick={onPick} /></section>
          {step === 3 && <aside><h2>Switching sequence</h2><Sequence res={res} /></aside>}
          {step === 4 && <aside><h2>Load</h2><LoadBar total={net.total_kw} outcome={res.outcome} /><h2>Rounds</h2><Rounds net={net} res={res} /></aside>}
        </div>
        {step === 4 && <section><h2>Voltage profile</h2><VoltageChart net={net} res={res} /></section>}
      </main>
    </div>
  );
}
