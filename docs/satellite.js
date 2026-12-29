export function inferSatellite(model, values) {
  if (
    values.length !== 9 ||
    values.some((x) => !Number.isFinite(x) || x < -1 || x > 1)
  )
    throw Error("Enter all nine NDVI values between −1 and 1.");
  const sum = (v) => v.reduce((a, b) => a + b, 0);
  const smooth = model.smoothing.map((row) =>
    sum(row.map((w, i) => w * values[i])),
  );
  const mean = sum(smooth) / 9;
  const x = [
    mean,
    Math.max(...smooth),
    Math.sqrt(sum(smooth.map((v) => (v - mean) ** 2)) / 9),
  ];
  if (x.some((v, i) => v < model.low[i] - 1e-8 || v > model.high[i] + 1e-8))
    throw Error(
      "NDVI summary is outside the study range. No estimate available.",
    );
  return (
    model.base + sum(x.map((v, i) => (v - model.means[i]) * model.weights[i]))
  );
}
