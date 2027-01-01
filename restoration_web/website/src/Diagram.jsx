// The 33-bus diagram, drawn as SVG (a drawing made of lines, circles and text).
// The server already decided the state of every line and bus; this file only chooses the look.
import { useRef, useState } from "react";
import { lineName, volts } from "./format.jsx";

// Change the positions of the server (x to the right, y up) into pixels (y down)
const px = (x) => 40 + x * 58;
const py = (y) => 140 - y * 66;
const WIDTH = px(17) + 48;
const HEIGHT = py(-3.8) + 34;

const LINE_TEXT = {
  live: "energized", dead: "no supply", fault: "faulted line", opened: "opened by the plan",
  tie_open: "open tie", tie_closed: "tie closed by the plan",
};
const BUS_TEXT = { live: "energized", dead: "no supply", shed: "load shed" };

export default function Diagram({ net, res, view, candidates = [], onPick }) {
  const [tip, setTip] = useState(null); // { x, y, rows } of the small information box
  const box = useRef(null);
  const state = res.views[view];
  const bus = Object.fromEntries(net.buses.map((b) => [b.bus, b]));

  // line -> its number in the switching sequence
  const stepOf = {};
  res.sequence.forEach((s) => {
    if (s.line && (view === "restored" || (view === "faulted" && s.step === 1))) stepOf[s.line] = s;
  });

  const showTip = (event, rows) => {
    const mark = event.currentTarget.getBoundingClientRect();
    const frame = box.current.getBoundingClientRect();
    const x = mark.left + mark.width / 2 - frame.left;
    const above = mark.top - frame.top > 120; // below the mark when there is no room above it
    setTip({ x: Math.min(Math.max(x, 115), frame.width - 115), above,
      y: above ? mark.top - frame.top - 8 : mark.bottom - frame.top + 8, rows });
  };
  const hover = (rows) => ({
    onMouseEnter: (e) => showTip(e, rows), onMouseLeave: () => setTip(null),
    onFocus: (e) => showTip(e, rows), onBlur: () => setTip(null),
  });

  const drawn = net.lines.map((line) => {
    const a = bus[line.from], b = bus[line.to];
    const [x1, y1, x2, y2] = [px(a.x), py(a.y), px(b.x), py(b.y)];
    const bracket = line.id === "9-15"; // the only tie between two buses of the same row
    const drop = py(-0.95);
    return {
      ...line, x1, y1, x2, y2, vertical: x1 === x2,
      path: bracket ? `M${x1} ${y1}V${drop}H${x2}V${y2}` : `M${x1} ${y1}L${x2} ${y2}`,
      mx: (x1 + x2) / 2, my: bracket ? drop : (y1 + y2) / 2, // where the switch sits
      state: state.lines[line.id], step: stepOf[line.id], candidate: candidates.includes(line.id),
    };
  });

  return (
    <div className="diagram" ref={box}>
      <div className="scroller" onScroll={() => setTip(null)}>
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={`Network diagram, ${view} state`}>
          {drawn.map((l) => <path key={l.id} className={`line ${l.state} ${l.candidate ? "candidate" : ""}`} d={l.path} />)}

          {drawn.map((l) => {
            const canPick = onPick && !l.tie && l.state !== "fault";
            const pick = () => { setTip(null); onPick(l.id); };
            const rows = [
              `${l.tie ? "Tie" : "Line"} ${lineName(l.id)}: ${LINE_TEXT[l.state]}`,
              `R = ${l.R} Ω, X = ${l.X} Ω`,
              l.step && `Switching step ${l.step.step}`,
              canPick && "Click to put the fault here",
            ].filter(Boolean);
            return (
              <g key={l.id} className={`switch ${l.state} ${canPick ? "can-pick" : ""}`} {...hover(rows)}
                {...(canPick && { role: "button", tabIndex: 0, "aria-label": `Put the fault on line ${lineName(l.id)}`,
                  onClick: pick, onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } } })}>
                <circle className="target" cx={l.mx} cy={l.my} r="15" />
                {l.state === "fault"
                  ? <path className="cross" d={`M${l.mx - 7} ${l.my - 7}l14 14m0 -14l-14 14`} />
                  : <rect x={l.mx - (l.step ? 7 : 4.5)} y={l.my - (l.step ? 7 : 4.5)} width={l.step ? 14 : 9} height={l.step ? 14 : 9} />}
              </g>
            );
          })}

          {net.buses.map((b) => {
            const s = state.buses[b.bus], V = state.V[b.bus - 1];
            const rows = b.bus === 1
              ? ["Bus 1: substation", "12.66 kV, V = 1.0000 p.u."]
              : [`Bus ${b.bus}: ${BUS_TEXT[s]}`, `P = ${b.P} kW, Q = ${b.Q} kvar`, V > 0 ? `V = ${volts(V)} p.u.` : "No voltage"];
            return (
              <g key={b.bus} className={`bus ${b.bus === 1 ? "source" : s}`} {...hover(rows)}>
                {b.bus === 1
                  ? <rect x={px(b.x) - 17} y={py(b.y) - 17} width="34" height="34" rx="3" />
                  : <circle cx={px(b.x)} cy={py(b.y)} r="16" />}
                <text x={px(b.x)} y={py(b.y) + 5}>{b.bus}</text>
              </g>
            );
          })}

          {drawn.filter((l) => l.step).map((l) => {
            const x = l.mx + (l.vertical ? 24 : 0), y = l.my - (l.vertical ? 0 : 28);
            return (
              <g key={l.id} className={`badge ${l.step.action}`}>
                <circle cx={x} cy={y} r="11" /><text x={x} y={y + 4.5}>{l.step.step}</text>
              </g>
            );
          })}
        </svg>
      </div>
      {tip && (
        <div className={`tip ${tip.above ? "" : "below"}`} role="status" style={{ left: tip.x, top: tip.y }}>
          {tip.rows.map((r, i) => (i === 0 ? <b key={r}>{r}</b> : <span key={r}>{r}</span>))}
        </div>
      )}
      <Legend view={view} state={state} candidates={candidates} />
    </div>
  );
}

// Explains only the marks that are in the drawing now
function Legend({ state, candidates }) {
  const lines = new Set(Object.values(state.lines)), buses = new Set(Object.values(state.buses));
  const line = (cls) => <svg width="30" height="12"><path className={`line ${cls}`} d="M1 6H29" /></svg>;
  const dot = (cls) => <svg width="16" height="16"><g className={`bus ${cls}`}><circle cx="8" cy="8" r="6.5" /></g></svg>;
  const items = [
    [true, line("live"), "Energized"],
    [lines.has("tie_closed"), line("tie_closed"), "Tie closed by the plan"],
    [candidates.length > 0, line("tie_open candidate"), "Candidate tie"],
    [lines.has("tie_open"), line("tie_open"), "Open tie"],
    [lines.has("opened"), line("opened"), "Line opened by the plan"],
    [lines.has("dead"), line("dead"), "Line without supply"],
    [buses.has("dead"), dot("dead"), "Bus without supply"],
    [buses.has("shed"), dot("shed"), "Load shed"],
    [lines.has("fault"), <svg key="x" width="16" height="16" className="switch"><path className="cross" d="M3 3l10 10m0 -10l-10 10" /></svg>, "Fault"],
  ];
  return <ul className="legend">{items.filter(([on]) => on).map(([, mark, name]) => <li key={name}>{mark}{name}</li>)}</ul>;
}
