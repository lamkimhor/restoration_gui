// Tab 1: the diagram, the switching sequence, and the state of all 37 switches.
import { useState } from "react";
import Diagram from "./Diagram.jsx";
import Sequence from "./Sequence.jsx";
import { lineName } from "./format.jsx";

const VIEWS = { base: "Normal", faulted: "After the fault", restored: "Restored" };
const isClosed = (state) => state === "live" || state === "dead" || state === "tie_closed";

export default function NetworkTab({ net, res, onPick }) {
  const [view, setView] = useState("restored");
  return (
    <div className="split">
      <section>
        <div className="heading">
          <h2>Network</h2>
          <div className="segments" role="group" aria-label="State of the network">
            {Object.entries(VIEWS).map(([key, name]) => (
              <button key={key} aria-pressed={view === key} onClick={() => setView(key)}>{name}</button>
            ))}
          </div>
        </div>
        <Diagram net={net} res={res} view={view} onPick={onPick} />
        <p className="hint">Click the switch in the middle of a line to put the fault there. Point at a bus or a switch for details.</p>
      </section>
      <aside>
        <h2>Switching sequence</h2>
        <Sequence res={res} />
        <p className="hint">Lines open before ties close, so the feeder never has a loop.</p>
      </aside>
      <details className="wide">
        <summary>State of all {net.lines.length} switches</summary>
        <div className="switches">
          {net.lines.map((l) => {
            const before = isClosed(res.views.base.lines[l.id]), after = isClosed(res.views.restored.lines[l.id]);
            const words = (closed) => (closed ? "closed" : "open");
            return (
              <div key={l.id} className={before !== after ? "changed" : ""}>
                <b>{l.tie ? "Tie" : "Line"} {lineName(l.id)}</b>
                <span>{before === after ? words(after) : `${words(before)} → ${words(after)}`}</span>
              </div>
            );
          })}
        </div>
      </details>
    </div>
  );
}
