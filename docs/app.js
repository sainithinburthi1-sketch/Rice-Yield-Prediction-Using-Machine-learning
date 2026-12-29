import { demoResult } from "./inference.js";
const $ = (id) => document.getElementById(id);
const store = {
  get(k, fallback) {
    try {
      return JSON.parse(localStorage.getItem(k)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set(k, v) {
    try {
      localStorage.setItem(k, JSON.stringify(v));
    } catch {}
  },
};
const groups = [
  [
    "Vegetation indices",
    [
      ["ndvi_mean", "Mean NDVI", 0.1, 0.95, 0.01],
      ["ndvi_max", "Maximum NDVI", 0.1, 1, 0.01],
      ["ndvi_std", "NDVI std. deviation", 0, 0.35, 0.01],
      ["evi_mean", "Mean EVI", 0.05, 0.85, 0.01],
      ["lswi_mean", "Mean LSWI", -0.3, 0.7, 0.01],
    ],
  ],
  [
    "Weather conditions",
    [
      ["temp_mean", "Mean temperature °C", 18, 38, 0.1],
      ["temp_max", "Daily max °C", 18, 46, 0.1],
      ["temp_min", "Daily min °C", 10, 38, 0.1],
      ["precip_total", "Rainfall total (mm)", 200, 2000, 1],
      ["precip_days", "Rainy days", 15, 120, 1],
      ["humidity_mean", "Mean humidity (%)", 40, 95, 1],
      ["solar_rad_mean", "Solar MJ/m²/day", 8, 30, 0.1],
    ],
  ],
  [
    "Soil properties",
    [
      ["clay", "Clay (%)", 5, 65, 0.1],
      ["sand", "Sand (%)", 5, 80, 0.1],
      ["silt", "Silt (%)", 0, 90, 0.1],
      ["organic_carbon", "Organic carbon (%)", 0.1, 5, 0.01],
      ["ph", "Soil pH", 4.5, 8.5, 0.1],
      ["bulk_density", "Bulk density (g/cm³)", 0.9, 1.8, 0.01],
    ],
  ],
];
let model,
  scenarios,
  records = [],
  result = null,
  mode = "demo",
  busy = false,
  history = store.get("ricesense-history", []),
  api = store.get("ricesense-api", "https://ricesense-api.onrender.com");
if (!api) api = "https://ricesense-api.onrender.com";
if (!Array.isArray(history)) history = [];
const names = ["Typical season", "Favourable season", "Dry & stressed season"];
function page(id) {
  for (const p of document.querySelectorAll(".page")) p.hidden = p.id !== id;
  for (const b of document.querySelectorAll(".nav"))
    b.classList.toggle("active", b.dataset.page === id);
  $("crumb").textContent = {
    predict: "Yield prediction",
    research: "Research dataset",
    history: "Prediction history",
    settings: "Backend settings",
  }[id];
  if (id === "research") drawChart();
  if (id === "history") renderHistory();
  window.scrollTo({ top: 0, behavior: "instant" });
}
document
  .querySelectorAll("[data-page]")
  .forEach((b) => b.addEventListener("click", () => page(b.dataset.page)));
document
  .querySelectorAll("[data-goto]")
  .forEach((b) => b.addEventListener("click", () => page(b.dataset.goto)));
function setMode(v) {
  if (busy) return;
  mode = v;
  const observed = v === "observed";
  $("field-info").hidden = !observed;
  document.querySelector(".model-panel").hidden = observed;
  document.querySelector(".result-head h2").textContent = observed
    ? "Field conditions"
    : "Demo estimate";
  $("empty").querySelector("h3").textContent = observed
    ? "Ready for observations"
    : "Ready for a prediction";
  $("empty").querySelector("p").textContent = observed
    ? "Enter a field boundary and completed season to retrieve observations."
    : "Choose a scenario to run the demo.";
  $("run").textContent = observed
    ? "Load field observations"
    : "Run yield prediction";
  const banner = $("mode-banner");
  banner.querySelector("strong").textContent =
    v === "demo" ? "Demo estimates only" : "Observed field conditions";
  banner.querySelector("span").textContent =
    v === "demo"
      ? "Simulated inputs and synthetic training data are not a validated field forecast. Use the research tab for measured district-level results."
      : "Field yield requires a model trained on matched harvests. Otherwise, you get environmental observations only.";
  $("demo-mode").classList.toggle("selected", v === "demo");
  $("observed-mode").classList.toggle("selected", v === "observed");
  $("demo-controls").hidden = v !== "demo";
  $("observed-controls").hidden = v !== "observed";
  $("header-mode").lastChild.textContent =
    v === "demo" ? " Demo workspace" : " Observed-data workspace";
  $("backend-notice").textContent = api
    ? "Configured backend: " + api
    : "No backend configured. Open Backend settings to connect your deployed API.";
  $("result").hidden = true;
  $("empty").hidden = false;
  $("result-mode").textContent =
    v === "demo" ? "Simulated" : "Observed request";
  $("result-caption").textContent = observed
    ? "Historical satellite and environmental data"
    : "Run the model to calculate a yield.";
  $("error").hidden = true;
  $("predict-form")
    .querySelectorAll("#demo-controls input")
    .forEach((i) => (i.disabled = v !== "demo"));
}
$("demo-mode").onclick = () => setMode("demo");
$("observed-mode").onclick = () => setMode("observed");
function renderFeatures() {
  const root = $("features");
  root.replaceChildren();
  groups.forEach(([name, items], idx) => {
    const d = document.createElement("details");
    d.className = "feature-group";
    d.open = idx === 0;
    const s = document.createElement("summary");
    s.textContent = name;
    d.append(s);
    const g = document.createElement("div");
    g.className = "field-grid";
    for (const [key, label, min, max, step] of items) {
      const l = document.createElement("label");
      l.textContent = label;
      const i = document.createElement("input");
      i.type = "number";
      i.id = "f-" + key;
      i.min = min;
      i.max = max;
      i.step = "any";
      i.required = true;
      i.inputMode = "decimal";
      i.disabled = mode !== "demo";
      l.append(i);
      g.append(l);
    }
    d.append(g);
    root.append(d);
  });
  setScenario();
}
function setScenario() {
  if (!scenarios) return;
  const f = scenarios[Number($("scenario").value)].features;
  for (const [k, v] of Object.entries(f)) $("f-" + k).value = v;
}
$("scenario").onchange = setScenario;
function collect() {
  const f = {};
  for (const [, items] of groups)
    for (const [key, label, min, max] of items) {
      const raw = $("f-" + key).value,
        n = Number(raw);
      if (raw === "" || !Number.isFinite(n) || n < min || n > max) {
        $("f-" + key).closest("details").open = true;
        throw Error(label + " must be between " + min + " and " + max);
      }
      f[key] = n;
    }
  if (f.ndvi_max < f.ndvi_mean)
    throw Error("Maximum NDVI must be at least the mean.");
  if (!(f.temp_min <= f.temp_mean && f.temp_mean <= f.temp_max))
    throw Error("Temperature must satisfy min ≤ mean ≤ max.");
  if (Math.abs(f.clay + f.sand + f.silt - 100) > 0.2)
    throw Error("Clay, sand and silt must total 100%.");
  if (!Number.isInteger(f.precip_days))
    throw Error("Rainy days must be a whole number.");
  return f;
}
function cleanURL(raw) {
  if (!raw.trim()) return "";
  let u;
  try {
    u = new URL(raw.trim());
  } catch {
    throw Error("Enter a valid backend URL.");
  }
  if (
    u.protocol !== "https:" &&
    !(
      u.protocol === "http:" &&
      ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname)
    )
  )
    throw Error("Use HTTPS for a remote backend.");
  if (u.username || u.password || u.search || u.hash)
    throw Error("URL must not contain credentials, a query or a fragment.");
  return u.href.replace(/\/$/, "");
}
function error(msg) {
  $("error").textContent = msg;
  $("error").hidden = false;
}
function getObserved() {
  const latitude = Number($("lat").value),
    longitude = Number($("lon").value),
    start_date = $("start").value,
    end_date = $("end").value;
  if (
    !$("lat").value ||
    !$("lon").value ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  )
    throw Error("Enter valid latitude and longitude.");
  const days = (Date.parse(end_date) - Date.parse(start_date)) / 86400000;
  if (
    !Number.isFinite(days) ||
    days < 30 ||
    days > 240 ||
    start_date < "2017-03-28" ||
    Date.parse(end_date) >= Date.now()
  )
    throw Error(
      "Enter a completed historical season of 30–240 days, after March 2017.",
    );
  let field;
  try {
    field = JSON.parse($("boundary").value);
  } catch {
    throw Error("Field boundary must be JSON coordinates.");
  }
  if (
    !Array.isArray(field) ||
    field.length < 3 ||
    field.length > 100 ||
    field.some(
      (p) =>
        !Array.isArray(p) ||
        p.length !== 2 ||
        p.some((v) => typeof v !== "number" || !Number.isFinite(v)) ||
        Math.abs(p[0] - longitude) > 0.05 ||
        Math.abs(p[1] - latitude) > 0.05,
    )
  )
    throw Error("Enter 3–100 valid vertices near the selected location.");
  if (!$("rice").checked)
    throw Error("Confirm that the boundary is a rice field.");
  return {
    mode: "observed",
    latitude,
    longitude,
    start_date,
    end_date,
    field,
    rice_confirmed: true,
  };
}
async function apiCall(path, options = {}) {
  const controller = new AbortController(),
    timeout = setTimeout(() => controller.abort(), 150000);
  try {
    const res = await fetch(api + path, {
      ...options,
      signal: controller.signal,
    });
    let data;
    try {
      data = await res.json();
    } catch {
      throw Error("Backend did not return JSON. Check the API URL.");
    }
    if (!res.ok)
      throw Error(
        typeof data.detail === "string"
          ? data.detail
          : "Backend request failed (" + res.status + ").",
      );
    return data;
  } catch (e) {
    if (e.name === "AbortError")
      throw Error("Request timed out. Please try again.");
    if (e instanceof TypeError)
      throw Error(
        "Could not reach this backend. Check its availability, HTTPS and CORS.",
      );
    throw e;
  } finally {
    clearTimeout(timeout);
  }
}
$("predict-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (busy) return;
  $("error").hidden = true;
  busy = true;
  $("run").disabled = true;
  $("demo-mode").disabled = true;
  $("observed-mode").disabled = true;
  $("run").textContent = "Calculating…";
  try {
    let r;
    if (mode === "demo") {
      if (!model) throw Error("Model is still loading.");
      r = demoResult(model, collect(), names[Number($("scenario").value)]);
    } else {
      if (!api) throw Error("Configure the backend in Backend settings.");
      r = await apiCall("/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(getObserved()),
      });
      if (
        r.mode !== "observed" ||
        r.data_sources?.vegetation !== "GEE" ||
        r.data_sources?.weather !== "open-meteo" ||
        r.data_sources?.soil !== "soilgrids"
      )
        throw Error(
          "Backend did not return verified observed-data provenance. Result rejected.",
        );
      if (r.field_yield_available === true) {
        if (
          r.model_metadata?.training_source !== "telangana_rice_field_v1" ||
          !Number.isFinite(r.yield_quintals_per_acre)
        )
          throw Error("Missing measured field training provenance.");
      } else if (
        r.field_yield_available !== false ||
        r.yield_quintals_per_acre !== null ||
        r.yield_kg_per_hectare !== null
      )
        throw Error(
          "The backend did not verify measured field training. No yield displayed.",
        );
    }
    r.saved_at = new Date().toISOString();
    result = r;
    history = [r, ...history].slice(0, 30);
    store.set("ricesense-history", history);
    showResult(r);
  } catch (e) {
    error(e.message);
    $("result").hidden = true;
    $("empty").hidden = false;
  } finally {
    busy = false;
    $("run").disabled = false;
    $("demo-mode").disabled = false;
    $("observed-mode").disabled = false;
    $("run").textContent =
      mode === "demo" ? "Run yield prediction" : "Load field observations";
  }
});
const fmt = (n, d = 1) =>
  Number.isFinite(n)
    ? n.toLocaleString("en-IN", {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      })
    : "—";
function showResult(r) {
  const only = r.mode === "observed" && !r.field_yield_available;
  document.querySelector(".metric-hero").hidden = only;
  document.querySelector(".range").hidden = only;
  document.querySelector(".warnings").open = only;
  $("empty").hidden = true;
  $("result").hidden = false;
  $("result-mode").textContent =
    r.mode === "demo" ? "Simulated" : "Observed inputs";
  $("result-caption").textContent =
    r.mode === "demo"
      ? r.scenario + " · synthetic model"
      : only
        ? "Observations only · field yield unavailable"
        : "Measured-harvest model · historical estimate";
  $("yield").textContent = fmt(r.yield_quintals_per_acre);
  $("kg").textContent = fmt(r.yield_kg_per_hectare, 0) + " kg/hectare";
  $("interval").textContent = r.confidence_interval
    ? fmt(r.confidence_interval.low) +
      "–" +
      fmt(r.confidence_interval.high) +
      " q/acre"
    : "Not available";
  document.querySelector(".range-track").hidden = !r.confidence_interval;
  $("range-note").textContent = r.interval_label || "No calibrated interval";
  $("r-ndvi").textContent = fmt(r.vegetation_stats?.ndvi_mean, 2);
  $("r-rain").textContent = fmt(r.weather_summary?.total_rainfall_mm, 0);
  $("r-ph").textContent = fmt(r.soil_summary?.ph, 1);
  $("warnings").replaceChildren();
  const training = r.model_metadata?.training_source || "unknown";
  for (const w of [
    "Training: " + training,
    "Inputs: " +
      Object.entries(r.data_sources || {})
        .map(([k, v]) => k + ": " + v)
        .join(", "),
    ...(r.warnings || []),
  ]) {
    const li = document.createElement("li");
    li.textContent = w;
    $("warnings").append(li);
  }
}
function download(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("download-result").onclick = () =>
  result &&
  download(
    "rice-yield-result.json",
    JSON.stringify(result, null, 2),
    "application/json",
  );
function renderHistory() {
  const root = $("history-list");
  root.replaceChildren();
  if (!history.length) {
    const p = document.createElement("p");
    p.textContent = "No predictions yet. Run a prediction to save a result.";
    root.append(p);
    return;
  }
  history.forEach((r) => {
    const row = document.createElement("div");
    row.className = "history-entry";
    const wrap = document.createElement("div"),
      title = document.createElement("strong"),
      p = document.createElement("p");
    title.textContent =
      r.mode === "observed" && !r.field_yield_available
        ? "Field observations · no verified yield"
        : fmt(r.yield_quintals_per_acre) +
          " q/acre · " +
          (r.mode === "demo" ? "Demo" : "Observed inputs");
    p.textContent =
      (r.scenario || "Field record") +
      " · " +
      new Date(r.saved_at).toLocaleString();
    wrap.append(title, p);
    const button = document.createElement("button");
    button.className = "secondary";
    button.textContent = "Download JSON";
    button.onclick = () =>
      download(
        "rice-yield-result.json",
        JSON.stringify(r, null, 2),
        "application/json",
      );
    row.append(wrap, button);
    root.append(row);
  });
}
$("clear-history").onclick = () => {
  if (history.length && confirm("Remove all locally saved predictions?")) {
    history = [];
    store.set("ricesense-history", history);
    renderHistory();
  }
};
$("api-url").value = api;
$("settings-form").onsubmit = (e) => {
  e.preventDefault();
  try {
    api = cleanURL($("api-url").value);
    store.set("ricesense-api", api);
    $("connection-msg").textContent = api
      ? "Backend URL saved. Test the connection before running observed mode."
      : "Backend URL cleared for this session; refresh to use the public RiceSense endpoint.";
    setMode(mode);
  } catch (e) {
    $("connection-msg").textContent = e.message;
  }
};
$("test-connection").onclick = async () => {
  const b = $("test-connection");
  try {
    const value = cleanURL($("api-url").value);
    if (!value) throw Error("Enter a backend URL first.");
    if (value !== api) throw Error("Save your URL before testing.");
    b.disabled = true;
    $("connection-msg").textContent = "Checking backend…";
    const r = await apiCall("/health");
    $("connection-msg").textContent =
      r.status === "ok"
        ? "Connected. Model training source: " +
          r.training_source +
          ". Earth Engine: " +
          (r.earth_engine_authenticated === true
            ? "authenticated; individual data requests still need verification"
            : r.earth_engine_authenticated === false
              ? "not authenticated (" +
                (r.earth_engine_status || "check backend configuration") +
                "); observed predictions are unavailable"
              : "status unavailable")
        : "Backend is not ready.";
  } catch (e) {
    $("connection-msg").textContent = e.message;
  } finally {
    b.disabled = false;
  }
};
function parseCSV(text) {
  const [head, ...rows] = text.trim().split(/\r?\n/),
    keys = head.split(",");
  return rows
    .filter(Boolean)
    .map((row) =>
      Object.fromEntries(
        row
          .split(",")
          .map((val, i) => [keys[i], i === 2 || i === 3 ? Number(val) : val]),
      ),
    );
}
function drawChart() {
  if ($("research").hidden || !records.length) return;
  const selected = $("district").value,
    series = records
      .filter((r) => r.district === selected)
      .sort((a, b) => a.harvest_year - b.harvest_year);
  const c = $("chart"),
    w = c.clientWidth || 600,
    h = 273,
    dpr = devicePixelRatio || 1;
  c.width = w * dpr;
  c.height = h * dpr;
  c.style.height = h + "px";
  const ctx = c.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);
  const pad = { l: 48, r: 18, t: 12, b: 33 };
  const max =
    Math.ceil(Math.max(...series.map((r) => r.yield_kg_ha)) / 1000) * 1000;
  const x = (y) => pad.l + ((y - 2013) / 11) * (w - pad.l - pad.r),
    y = (v) => h - pad.b - (v / max) * (h - pad.t - pad.b);
  ctx.font = "12px system-ui";
  ctx.fillStyle = "#66756a";
  ctx.strokeStyle = "#e5ebe4";
  for (let i = 0; i <= 4; i++) {
    const val = (max * i) / 4,
      yy = y(val);
    ctx.beginPath();
    ctx.moveTo(pad.l, yy);
    ctx.lineTo(w - pad.r, yy);
    ctx.stroke();
    ctx.fillText(Math.round(val), 2, yy + 4);
  }
  for (let yr = 2013; yr <= 2024; yr += 3) {
    ctx.fillText(String(yr), x(yr) - 13, h - 9);
  }
  ctx.beginPath();
  series.forEach((r, i) =>
    i
      ? ctx.lineTo(x(r.harvest_year), y(r.yield_kg_ha))
      : ctx.moveTo(x(r.harvest_year), y(r.yield_kg_ha)),
  );
  ctx.strokeStyle = "#28764a";
  ctx.lineWidth = 2.5;
  ctx.stroke();
  for (const r of series) {
    ctx.beginPath();
    ctx.arc(x(r.harvest_year), y(r.yield_kg_ha), 3, 0, Math.PI * 2);
    ctx.fillStyle = "#28764a";
    ctx.fill();
  }
  $("chart-note").textContent =
    series.length +
    " reported observations · Latest: " +
    series.at(-1).harvest_year +
    " — " +
    fmt(series.at(-1).yield_kg_ha, 0) +
    " kg/ha";
}
$("district").onchange = drawChart;
window.addEventListener("resize", drawChart);
$("download-data").onclick = () => {
  const a = document.createElement("a");
  a.href = "telangana_district_yield.csv";
  a.download = "telangana_district_yield.csv";
  a.click();
};
async function init() {
  try {
    const [m, s, c] = await Promise.all([
      fetch("model.json").then((r) => r.json()),
      fetch("scenarios.json").then((r) => r.json()),
      fetch("telangana_district_yield.csv?tg=26").then((r) => r.text()),
    ]);
    model = m;
    scenarios = s;
    records = parseCSV(c).map((r) => ({
      ...r,
      district: r.district + " / " + r.season,
      harvest_year: r.start_year,
    }));
    renderFeatures();
    for (const d of [...new Set(records.map((r) => r.district))].sort()) {
      const o = document.createElement("option");
      o.value = d;
      o.textContent = d
        .replace(/_/g, " ")
        .replace(/\b\w/g, (k) => k.toUpperCase());
      $("district").append(o);
    }
    $("district").value = "Karimnagar / Kharif";
    drawChart();
  } catch (e) {
    error("Unable to load the model or dataset. Refresh the page.");
  }
}
init();
if (location.hash === "#observed") setMode("observed");
