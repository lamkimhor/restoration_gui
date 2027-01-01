// The voltage at every bus, drawn as SVG. Each curve is one connected line from bus 1 to
// bus 33. Where buses have no supply, a dotted line joins the live buses on both sides.
import { useState } from "react";
import { volts } from "./format.jsx";

const CURVES = { base: "Normal", faulted: "After the fault", restored: "Restored" };
// The names above the chart: bus 18 and bus 19 (for example) are on different branches
const BRANCHES = [["Main feeder", 1, 18], ["19–22", 19, 22], ["23–25", 23, 25], ["26–33", 26, 33]];
const W = 1120, H = 430, LEFT = 62, RIGHT = 20, TOP = 34, BOTTOM = 48;
const buses = Array.from({ length: 33 }, (_, i) => i + 1);

export default function VoltageChart({ net, res, show = ["base", "faulted", "restored"] }) {
  const [at, setAt] = useState(null); // the bus under the mouse
  const V = (curve, bus) => res.views[curve].V[bus - 1];

  const lowest = Math.min(net.V_limit, ...show.flatMap((c) => res.views[c].V.filter((v) => v > 0)));
  const bottom = Math.floor((lowest - 0.005) * 50) / 50; // round down to a multiple of 0.02
  const x = (bus) => LEFT + ((bus - 0.5) * (W - LEFT - RIGHT)) / 33;
  const y = (v) => TOP + ((1.005 - v) * (H - TOP - BOTTOM)) / (1.005 - bottom);
  const ticks = [];
  for (let v = 1; v >= bottom - 1e-9; v -= 0.02) ticks.push(v);

  // Join the live buses in order. solid = the next bus is also live, dotted = dead buses in between
  const join = (curve, dotted) => {
    const live = buses.filter((b) => V(curve, b) > 0);
    return live.slice(1).map((b, i) => [live[i], b])
      .filter(([from, to]) => (to - from > 1) === dotted)
      .map(([from, to]) => `M${x(from).toFixed(1)} ${y(V(curve, from)).toFixed(1)}L${x(to).toFixed(1)} ${y(V(curve, to)).toFixed(1)}`)
      .join("");
  };
  const hasDotted = show.some((c) => join(c, true));

  const markMin = show.includes("restored") && res.verdict !== "none";
  return (
    <div className="chart">
      <ul className="legend">
        {show.map((c) => <li key={c}><svg width="30" height="12"><path className={`curve ${c}`} d="M1 6H29" /></svg>{CURVES[c]}</li>)}
        <li><svg width="30" height="12"><path className="limit" d="M1 6H29" /></svg>Lower limit {net.V_limit.toFixed(2)} p.u.</li>
        {hasDotted && <li><svg width="30" height="12"><path className="curve dotted faulted" d="M1 6H29" /></svg>No supply between these buses</li>}
      </ul>
      <div className="scroller">
        <div className="plot">
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Voltage at each bus" onMouseLeave={() => setAt(null)}>
            {ticks.map((v) => <g key={v}><path className="grid" d={`M${LEFT} ${y(v)}H${W - RIGHT}`} /><text className="tick end" x={LEFT - 10} y={y(v) + 4}>{v.toFixed(2)}</text></g>)}
            {BRANCHES.map(([name, first, last]) => (
              <g key={name}>
                {first > 1 && <path className="divider" d={`M${x(first - 0.5)} ${TOP - 10}V${H - BOTTOM}`} />}
                <text className="tick" x={(x(first) + x(last)) / 2} y={TOP - 14}>{name}</text>
              </g>
            ))}
            {buses.map((b) => <text key={b} className="tick" x={x(b)} y={H - BOTTOM + 20}>{b}</text>)}
            <text className="tick" x={(LEFT + W - RIGHT) / 2} y={H - 6}>Bus</text>
            <text className="tick" transform={`translate(14 ${(TOP + H - BOTTOM) / 2}) rotate(-90)`}><tspan fontStyle="italic">V</tspan> (p.u.)</text>
            {at && <path className="cursor" d={`M${x(at)} ${TOP}V${H - BOTTOM}`} />}
            <path className="limit" d={`M${LEFT} ${y(net.V_limit)}H${W - RIGHT}`} />
            {show.map((c) => <path key={c} className={`curve ${c}`} d={join(c, false)} />)}
            {show.map((c) => <path key={c} className={`curve dotted ${c}`} d={join(c, true)} />)}
            {show.map((c) => buses.filter((b) => V(c, b) > 0).map((b) => <circle key={c + b} className={`point ${c}`} cx={x(b)} cy={y(V(c, b))} r="4" />))}
            {markMin && <circle className="lowest" cx={x(res.V_min_bus)} cy={y(res.V_min)} r="9" />}
            {buses.map((b) => <rect key={b} className="target" x={x(b - 0.5)} y={TOP} width={x(2) - x(1)} height={H - TOP - BOTTOM} onMouseEnter={() => setAt(b)} onClick={() => setAt(b)} />)}
          </svg>
          {at && (
            <div className="tip side" style={{ left: `${(100 * x(at)) / W}%`, top: 40, transform: at > 20 ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}>
              <b>Bus {at}</b>
              {show.map((c) => <span key={c}>{CURVES[c]}: {V(c, at) > 0 ? `${volts(V(c, at))} p.u.` : "no supply"}</span>)}
            </div>
          )}
        </div>
      </div>
      {markMin && <p className="hint">The ring marks the lowest restored voltage: {volts(res.V_min)} p.u. at bus {res.V_min_bus}.</p>}
    </div>
  );
}
