import test from 'node:test';
import assert from 'node:assert/strict';
import { canPredict, fieldCenter } from '../src/predictionValidation.js';

const demo = { loading: false, drawing: false, location: { lat: 17, lon: 80 },
  start: '2024-06-01', end: '2024-10-31', mode: 'demo', field: [], riceConfirmed: false };
test('demo allows historical point selection', () => assert.equal(canPredict(demo), true));
test('invalid and reversed dates are rejected', () => {
  for (const end of ['', '2024-05-01', '2024-06-02', '2026-06-01'])
    assert.equal(canPredict({...demo, end}), false);
});
test('observed mode requires confirmed completed polygon', () => {
  const field = [[80,17],[80.001,17],[80.001,17.001]];
  assert.equal(canPredict({...demo, mode:'observed', field}), false);
  assert.equal(canPredict({...demo, mode:'observed', field, riceConfirmed:true}), true);
});
test('prevents prediction while drawing/loading', () => {
  assert.equal(canPredict({...demo, loading:true}), false);
  assert.equal(canPredict({...demo, drawing:true}), false);
});
test('field center preserves longitude and latitude order', () => {
  assert.deepEqual(fieldCenter([[80,17],[81,18],[82,19]]), {lat:18,lon:81});
});
