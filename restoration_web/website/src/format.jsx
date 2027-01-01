// Small helpers that turn numbers and lists into text.
export const kW = (x, digits = 0) => `${x.toFixed(digits)} kW`;
export const volts = (x) => (x == null ? "–" : x.toFixed(4));
export const lineName = (id) => id.replace("-", "–");
export const lineList = (ids) => ids.map(lineName).join(", ") || "none";
export const busCount = (n) => (n === 1 ? "1 bus" : `${n} buses`);
export const signed = (x, digits) => {
  const text = Math.abs(x).toFixed(digits);
  return Number(text) === 0 ? text : (x < 0 ? "−" : "+") + text;
};

// A symbol with a subscript, for example <Sym v="V" sub="min" />
export const Sym = ({ v, sub }) => (
  <span className="sym"><i>{v}</i><sub>{sub}</sub></span>
);

// Save a table as a CSV file. rows = list of lists; the first list holds the column names.
export function downloadCsv(name, rows) {
  const text = rows.map((r) => r.map((x) => `"${String(x).replaceAll('"', '""')}"`).join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
