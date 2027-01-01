// The box with all 32 lines, and the arrows to go to the line before or after.
// It is used in the header of the normal page and in presentation mode.
import { lineName } from "./format.jsx";

export default function FaultPicker({ net, line, onPick, releaseKeys = false }) {
  const ids = net.lines.filter((l) => !l.tie).map((l) => l.id);
  const at = ids.indexOf(line);
  const choose = (event) => {
    onPick(event.target.value);
    if (releaseKeys) event.target.blur(); // so the arrow keys move the presentation again
  };
  return (
    <div className="field">
      <label htmlFor="fault-line">Faulted line</label>
      <div className="picker">
        <button aria-label="Previous line" disabled={at <= 0} onClick={() => onPick(ids[at - 1])}>‹</button>
        <select id="fault-line" value={at < 0 ? "" : line} onChange={choose}>
          {at < 0 && <option value="">Choose</option>}
          {ids.map((id) => <option key={id} value={id}>{lineName(id)}</option>)}
        </select>
        <button aria-label="Next line" disabled={at === ids.length - 1} onClick={() => onPick(ids[at + 1])}>›</button>
      </div>
    </div>
  );
}
