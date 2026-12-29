export function estimate(model, values, season = "Kharif") {
  if (model.seasonal) {
    if (!["Kharif", "Rabi"].includes(season))
      throw Error("Select Kharif or Rabi");
    model = { ...model, ...model.seasonal[season] };
  }
  if (
    values.length !== model.weights.length ||
    values.some(
      (v, i) => !Number.isFinite(v) || v < model.low[i] || v > model.high[i],
    )
  )
    throw Error("Enter every value within the displayed training range.");
  // Exact interventional linear SHAP relative to the fit sample.
  const effects = values.map((v, i) => (v - model.means[i]) * model.weights[i]);
  const yieldKg = model.base + effects.reduce((a, b) => a + b, 0);
  return {
    yieldKg,
    effects,
    lo: Math.max(0, yieldKg - model.radius),
    hi: yieldKg + model.radius,
  };
}
