import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {infer,demoResult} from '../docs/inference.js';
const read = name => fs.readFileSync(new URL('../docs/'+name,import.meta.url),'utf8');
const model=JSON.parse(read('model.json')),cases=JSON.parse(read('scenarios.json'));
for(const [i,c] of cases.entries())test('Python/JS parity scenario '+i,()=>{assert.ok(Math.abs(infer(model,c.features)-c.expected)<0.001);const r=demoResult(model,c.features,'test');assert.equal(r.mode,'demo');assert.equal(r.data_sources.soil,'simulated');assert.ok(r.confidence_interval.low<=r.yield_quintals_per_acre);assert.ok(r.confidence_interval.high>=r.yield_quintals_per_acre);});
test('missing feature rejected',()=>assert.throws(()=>infer(model,{})));
test('regional CSV count',()=>assert.equal(read('punjab_district_yield.csv').trim().split(/\r?\n/).length-1,426));
