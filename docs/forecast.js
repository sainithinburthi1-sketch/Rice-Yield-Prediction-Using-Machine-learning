import { estimate } from "./measured.js";
const el = (id) => document.getElementById(id);
const key = "harvest-telangana-v1";
const fmt = (v) => Math.round(v).toLocaleString("en-IN");
let models,
  examples,
  history = [];
const mode = () => el("model").value;
const names = () =>
  mode() === "district"
    ? ["3 seasons ago", "2 seasons ago", "Last season"]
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
    ? (row ? "Historical example for " + (row[0] + 1) + ". " : "") +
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
    (district ? "2019–20" : "2013–20") +
    "). With locations also held out, error was " +
    fmt(v.geoMAE) +
    " kg/ha. " +
    (district
      ? "Reusing last year’s yield gave " + fmt(v.lastMAE) + " kg/ha error. Test R² was −0.444. The model explains district differences poorly."
      : "Trials are small and may not represent your farm.") +
    " The displayed range covered " +
    (v.coverage * 100).toFixed(1) +
    "% of test observations. Future coverage may differ.";
}
function calculate(save) {
  const m = models[mode()],
    values = names().map((_, i) => el("v" + i).valueAsNumber);
  const result = estimate(m, values);
  const place = mode() === "district" && el("example").value;
  const title = place
    ? place + " · " + (examples[place][0] + 1)
    : el("model").selectedOptions[0].text;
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
  line("effects", "Training average " + fmt(m.base));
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
    el("guide").textContent = el("guide").textContent.replace(
      /^Historical example for \d+. /,
      "",
    );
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
    ["harvest.json?tg=1", "examples.json?tg=1"].map(load),
  );
  for (const name of Object.keys(examples))
    el("example").add(new Option(name, name));
  el("example").value = "Telangana / Karimnagar / Kharif";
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
