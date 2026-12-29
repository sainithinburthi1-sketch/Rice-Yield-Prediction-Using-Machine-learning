import { estimate } from "./measured.js?tg=26";
const el = (id) => document.getElementById(id);
const key = "harvest-telangana-v2";
const fmt = (v) => Math.round(v).toLocaleString("en-IN");
let models,
  examples,
  history = [];
const mode = () => el("model").value;
const names = () =>
  mode() === "district"
    ? ["2022–23", "2023–24", "2024–25"]
    : ["Mean plant height"];
function line(id, text) {
  const div = document.createElement("div");
  div.textContent = text;
  el(id).append(div);
}
function recent() {
  el("list").replaceChildren();
  for (const row of history) line("list", row);
  if (!history.length) line("list", "No saved forecasts yet.");
}
function reset() {
  el("amount").textContent = "Ready to estimate";
  el("scope").textContent = "MODEL OUTPUT";
  for (const id of ["range", "effects", "error"]) el(id).replaceChildren();
}
function inputs() {
  reset();
  const district = mode() === "district",
    m = models[mode()],
    v = m.metrics;
  el("district").hidden = !district;
  const row = district && examples[el("example").value];
  el("guide").textContent = district
    ? (row ? "2025–26 forecast. " : "") +
      "Use three consecutive yields for the same district and season in kg/ha. Use only Telangana data, all Kharif or all Rabi. Years refer to season starts. District averages cannot predict an individual plot."
    : "Indian trials, not Telangana-specific. Experimental only. Measure average rice height " +
      mode() +
      " days after sowing or transplanting. Trials mix both methods. Error can be large.";
  el("fields").replaceChildren();
  names().forEach((name, i) => {
    const input = document.createElement("input"),
      label = document.createElement("label");
    input.type = "number";
    input.id = "v" + i;
    input.step = "any";
    input.required = true;
    input.min = m.low[i];
    input.max = m.high[i];
    label.htmlFor = input.id;
    label.textContent =
      name +
      " (" +
      (district ? "kg/ha" : "cm") +
      ") · " +
      Math.ceil(m.low[i] * 10) / 10 +
      "–" +
      Math.floor(m.high[i] * 10) / 10;
    if (row) input.value = row[i + 1];
    el("fields").append(label, input);
  });
  el("metrics").textContent =
    "Average absolute error was " +
    fmt(v.mae) +
    " kg/ha on " +
    v.test +
    " held-out observations (" +
    (district ? "2023–24 and 2024–25" : "2013–20") +
    "). With locations also held out, error was " +
    fmt(v.geoMAE) +
    " kg/ha. " +
    (district
      ? "Reusing last year’s yield gave " +
        fmt(v.lastMAE) +
        " kg/ha error. The prior model averaged 275 kg/ha error. Rolling R² was 0.506. These are retrospective comparisons."
      : "Trials are small and may not represent your farm.") +
    " The displayed range covered " +
    (v.coverage * 100).toFixed(1) +
    "% of test observations. Future coverage may differ.";
}
function calculate(save) {
  const m = models[mode()],
    values = names().map((_, i) => el("v" + i).valueAsNumber);
  const result = estimate(m, values, el("season").value);
  const place = mode() === "district" && el("example").value;
  const title = place
    ? place + " · 2025–26 forecast"
    : el("model").selectedOptions[0].text +
      (mode() === "district" ? " · " + el("season").value : "");
  el("scope").textContent = title;
  el("amount").textContent = fmt(result.yieldKg) + " kg/ha";
  el("range").textContent =
    (result.yieldKg / 247.105).toFixed(1) +
    " q/acre · Residual range " +
    fmt(result.lo) +
    "–" +
    fmt(result.hi) +
    " kg/ha";
  el("effects").replaceChildren();
  line("effects", "Linear SHAP · contributions in kg/ha");
  line(
    "effects",
    "Reference yield " + fmt(m.seasonal?.[el("season").value]?.base ?? m.base),
  );
  result.effects.forEach((v, i) =>
    line("effects", names()[i] + "  " + (v > 0 ? "+" : "") + fmt(v)),
  );
  line("effects", "These associations do not imply causation.");
  if (save) {
    history = [
      new Date().toLocaleDateString() +
        " · " +
        title +
        " · " +
        values.join(", ") +
        " → " +
        el("amount").textContent +
        " " +
        el("notes").value,
      ...history,
    ].slice(0, 30);
    try {
      localStorage.setItem(key, JSON.stringify(history));
    } catch {
      el("error").textContent = "Browser storage unavailable.";
    }
    recent();
  }
}
el("clear").onclick = () => {
  history = [];
  recent();
  localStorage.removeItem(key);
};
el("forecast").onsubmit = (e) => {
  e.preventDefault();
  try {
    calculate(true);
  } catch (err) {
    el("error").textContent = err.message;
  }
};
el("fields").oninput = () => {
  reset();
  if (el("example").value) {
    el("example").value = "";
  }
};
async function load(file) {
  for (let i = 0; i < 2; i++) {
    try {
      const r = await fetch(file);
      if (r.ok) return await r.json();
    } catch {}
  }
  throw Error("Could not load " + file + ". Reload to retry.");
}
try {
  [models, examples] = await Promise.all(
    ["harvest.json?tg=26", "examples.json?tg=26"].map(load),
  );
  function updateSeason() {
    const district = el("example").value.split(" / ")[1] || "Karimnagar";
    el("example").length = 1;
    for (const name of Object.keys(examples)) {
      if (name.endsWith(" / " + el("season").value))
        el("example").add(new Option(name, name));
    }
    el("example").value =
      "Telangana / " + district + " / " + el("season").value;
    inputs();
  }
  el("season").onchange = updateSeason;
  updateSeason();
  el("model").onchange = el("example").onchange = inputs;
  try {
    const rows = JSON.parse(localStorage.getItem(key));
    if (Array.isArray(rows)) history = rows.slice(0, 30);
  } catch {}
  inputs();
  recent();
  el("run").disabled = false;
  calculate(false);
} catch (err) {
  el("amount").textContent = "Unavailable";
  el("error").textContent = err.message;
}
