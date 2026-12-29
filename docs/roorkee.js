import { inferSatellite } from "./satellite.js";
const el = (id) => document.getElementById(id);
const kg = (x) => Math.round(x).toLocaleString("en-IN") + " kg/ha";
let model, rows;
function chart(values) {
  const days = model.dates.map(
    (d) => (Date.parse(d) - Date.parse(model.dates[0])) / 86400000,
  );
  const lo = Math.min(0, ...values),
    hi = Math.max(0.8, ...values);
  const x = (i) => 36 + (309 * days[i]) / days.at(-1),
    y = (v) => 115 - (104 * (v - lo)) / (hi - lo);
  const ticks = [lo, (lo + hi) / 2, hi];
  el("chart").innerHTML =
    ticks
      .map(
        (t) =>
          '<path stroke="#55786a" d="M36 ' +
          y(t) +
          'H350"/><text fill="white" font-size="11" x="0" y="' +
          (y(t) + 4) +
          '">' +
          t.toFixed(1) +
          "</text>",
      )
      .join("") +
    '<polyline fill="none" stroke="#e2f6ac" stroke-width="2" points="' +
    values.map((v, i) => x(i) + "," + y(v)).join(" ") +
    '"/>' +
    values
      .map(
        (v, i) =>
          '<circle fill="#e2f6ac" cx="' +
          x(i) +
          '" cy="' +
          y(v) +
          '" r="3.5"><title>' +
          model.dates[i] +
          " · " +
          v.toFixed(3) +
          "</title></circle>",
      )
      .join("") +
    [0, 2, 8]
      .map(
        (i) =>
          '<text fill="white" font-size="11" x="' +
          (x(i) - 16) +
          '" y="139">' +
          model.dates[i].slice(5) +
          "</text>",
      )
      .join("");
}
function clear() {
  el("amount").textContent = "Awaiting data";
  el("error").textContent = el("method").textContent = "";
  el("compare").hidden = el("chartlabel").hidden = true;
  el("chart").replaceChildren();
  el("chart").style.display = "none";
}
function show(values, prediction, method, actual) {
  el("amount").textContent = kg(prediction);
  el("method").textContent = method;
  el("compare").hidden = actual === undefined;
  if (actual !== undefined) {
    el("actual").textContent = kg(actual);
    el("difference").textContent = kg(Math.abs(actual - prediction));
  }
  el("chartlabel").hidden = false;
  el("chart").style.display = "block";
  chart(values);
}
function update() {
  clear();
  const source = el("source").value;
  for (const id of ["survey", "manual", "polygon"])
    el(id).hidden = source !== id;
  el("entry").hidden = source === "survey";
  el("confirm").checked = false;
  for (const i of el("inputs").children)
    i.lastChild.disabled = source !== "manual";
  const key = el("validation").value;
  const metric = model[key + "_cv"];
  el("scores").textContent =
    "Holding out each " +
    key +
    " in turn, average error was " +
    kg(metric.mae) +
    ". Predicting the training average gave " +
    kg(metric.baseline_mae) +
    ". R² was " +
    metric.r2.toFixed(3) +
    ", indicating poor agreement with harvest differences.";
  if (source === "survey") {
    const row = rows[Number(el("sample").value)];
    show(row.ndvi, row[key], "Held-out " + key + " · Kharif 2024", row.actual);
  }
}
el("entry").oninput = clear;
el("entry").onsubmit = async (e) => {
  e.preventDefault();
  clear();
  const polygon = el("source").value === "polygon";
  el("run").disabled =
    el("source").disabled =
    el("ring").disabled =
    el("confirm").disabled =
      true;
  try {
    if (!polygon) {
      const values = Array.from(
        el("inputs").querySelectorAll("input"),
        (i) => i.valueAsNumber,
      );
      show(
        values,
        inferSatellite(model, values),
        "User-supplied NDVI · all 15 fields used for fitting",
      );
    } else {
      const field = JSON.parse(el("ring").value);
      if (
        !Array.isArray(field) ||
        field.length < 3 ||
        field.length > 100 ||
        field.some(
          (p) =>
            !Array.isArray(p) || p.length !== 2 || !p.every(Number.isFinite),
        )
      )
        throw Error("Enter 3–100 coordinate pairs.");
      el("amount").textContent = "Reading imagery…";
      const r = await fetch(
        "https://ricesense-api.onrender.com/satellite/roorkee",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            region: "Roorkee",
            season: "Kharif 2024",
            rice_confirmed: true,
            field,
          }),
          signal: AbortSignal.timeout(150000),
        },
      );
      const data = await r.json();
      if (!r.ok)
        throw Error(
          typeof data.detail === "string"
            ? data.detail
            : "Check the polygon and try again.",
        );
      const values = model.dates.map((d) => data.observations[d]);
      if (
        data.input_source !== "Earth Engine" ||
        !Number.isFinite(data.yield_kg_ha) ||
        Math.abs(inferSatellite(model, values) - data.yield_kg_ha) > 0.01
      )
        throw Error("Satellite result could not be verified.");
      show(
        values,
        data.yield_kg_ha,
        "Earth Engine · experimental extraction, preprocessing may differ from the survey",
      );
    }
  } catch (err) {
    clear();
    el("error").textContent =
      err instanceof SyntaxError
        ? "Check the polygon JSON or API availability."
        : err.message;
  } finally {
    el("run").disabled =
      el("source").disabled =
      el("ring").disabled =
      el("confirm").disabled =
        false;
  }
};
try {
  [model, rows] = await Promise.all(
    ["roorkee.json", "roorkee-examples.json"].map(async (url) =>
      (await fetch(url)).json(),
    ),
  );
  rows.forEach((_, i) =>
    el("sample").add(new Option("Field " + String(i + 1).padStart(2, "0"), i)),
  );
  model.dates.forEach((date) => {
    const label = document.createElement("label"),
      i = document.createElement("input");
    label.textContent = date.slice(5);
    i.type = "number";
    i.step = "any";
    i.min = -1;
    i.max = 1;
    i.required = true;
    i.setAttribute("aria-label", date);
    label.append(i);
    el("inputs").append(label);
  });
  for (const id of ["source", "sample", "validation"]) el(id).onchange = update;
  el("source").disabled = false;
  update();
} catch {
  clear();
  el("error").textContent = "Unable to load the study. Refresh to retry.";
}
