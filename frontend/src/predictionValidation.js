export function canPredict({ loading, drawing, location, start, end, mode, field, riceConfirmed }) {
  const days = (Date.parse(end) - Date.parse(start)) / 86400000;
  if (loading || drawing || !location || !Number.isFinite(days) || days < 30 || days > 240) return false;
  if (mode === 'observed') {
    return !!riceConfirmed && field.length >= 3 && Date.parse(end) < Date.now();
  }
  return true;
}

export function fieldCenter(field) {
  if (field.length < 3) return null;
  return { lat: field.reduce((a, v) => a + v[1], 0) / field.length,
           lon: field.reduce((a, v) => a + v[0], 0) / field.length };
}
