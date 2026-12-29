import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {infer,demoResult} from '../docs/inference.js';
const read = name => fs.readFileSync(new URL('../docs/'+name,import.meta.url),'utf8');
const model=JSON.parse(read('model.json')),cases=JSON.parse(read('scenarios.json'));
for(const [i,c] of cases.entries())test('Python/JS parity scenario '+i,()=>{assert.ok(Math.abs(infer(model,c.features)-c.expected)<0.001);const r=demoResult(model,c.features,'test');assert.equal(r.mode,'demo');assert.equal(r.data_sources.soil,'simulated');assert.ok(r.confidence_interval.low<=r.yield_quintals_per_acre);assert.ok(r.confidence_interval.high>=r.yield_quintals_per_acre);});
test('missing feature rejected',()=>assert.throws(()=>infer(model,{})));
test('regional CSV count',()=>assert.equal(read('telangana_district_yield.csv').trim().split(/\r?\n/).length-1,622));

import {estimate} from '../docs/measured.js';
const measured=JSON.parse(read('harvest.json'));
for(const [name,m] of Object.entries(measured)){
  test('measured '+name,()=>{
    assert.equal(estimate(m,m.means).yieldKg,m.base);
    assert.throws(()=>estimate(m,[NaN]));
    assert.throws(()=>estimate(m,[]));
    assert.throws(()=>estimate(m,m.high.map(x=>x+1)));
    assert.equal(m.metrics.fit+m.metrics.cal+m.metrics.test,m.metrics.n);
  });
}
test('all district examples in domain',()=>{
  for(const row of Object.values(JSON.parse(read('examples.json'))))
    assert.ok(estimate(measured.district,row.slice(1)).yieldKg>0);
});
test('Telangana only, separate seasons and measured history',()=>{
  const rows=read('telangana_district_yield.csv').trim().split(/\r?\n/).slice(1);
  const data=new Map();
  for(const row of rows){
    const [district,season,year,value,state]=row.split(',');
    assert.equal(state,'Telangana');
    assert.ok(['Kharif','Rabi'].includes(season));
    assert.ok(!['Daman','Dadra And Nagar Haveli'].includes(district));
    data.set([state,district,season,year].join(' / '),Number(value));
  }
  assert.equal(data.size,622);
  for(const [name,[end,...values]] of Object.entries(JSON.parse(read('examples.json'))))
    values.forEach((v,i)=>assert.equal(v,data.get(name+' / '+(end-2+i))));
});
test('all 32 districts have both seasons with matching reference predictions',()=>{
 const m=measured.district,rows=JSON.parse(read('examples.json'));
 assert.equal(Object.keys(rows).length,64);
 for(const season of ['Kharif','Rabi']){
  const ref=m.seasonal[season];
  assert.equal(estimate(m,ref.means,season).yieldKg,ref.base);
  assert.equal(Object.keys(rows).filter(k=>k.endsWith(' / '+season)).length,32);
 }
 assert.throws(()=>estimate(m,m.means,'Summer'));
});

import {inferSatellite} from '../docs/satellite.js';
test('Roorkee satellite model rejects missing and out-of-domain series',()=>{
 const m=JSON.parse(read('roorkee.json')),examples=JSON.parse(read('roorkee-examples.json'));
 assert.equal(examples.length,15);
 for(const e of examples)assert.ok(Number.isFinite(inferSatellite(m,e.ndvi)));
 assert.throws(()=>inferSatellite(m,[]));
 assert.throws(()=>inferSatellite(m,Array(9).fill(0)));
 assert.throws(()=>inferSatellite(m,Array(9).fill(NaN)));
});
