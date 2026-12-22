export function infer(model, features) {
  let x=model.metadata.features.map((k,i)=>{
    const v=features[k]; if(typeof v!=="number"||!Number.isFinite(v))throw Error("Missing or invalid "+k);
    return (Math.fround(v)-model.mean[i])/model.scale[i];
  });
  for(let l=0;l<model.layers.length;l++){
    const {weights,bias}=model.layers[l];
    x=bias.map((b,j)=>{let v=b;for(let i=0;i<x.length;i++)v+=x[i]*weights[i][j];return l===model.layers.length-1?v:Math.max(0,v)});
  }
  if(!Number.isFinite(x[0]))throw Error("Model returned invalid output");
  return x[0];
}
export function demoResult(model,features,scenario){
  const q=Math.round(Math.max(0,infer(model,features))*10)/10, r=model.metadata.interval.radius_q_acre;
  return {mode:"demo",scenario,yield_quintals_per_acre:q,yield_kg_per_hectare:Math.round(q*247.105),confidence_interval:{low:Math.round(Math.max(0,q-r)*10)/10,high:Math.round((q+r)*10)/10},interval_label:"90% nominal synthetic residual range",vegetation_stats:{ndvi_mean:features.ndvi_mean},soil_summary:{ph:features.ph},weather_summary:{total_rainfall_mm:features.precip_total},data_sources:{vegetation:"simulated",weather:"simulated",soil:"simulated"},model_metadata:model.metadata,features,warnings:["All inputs are simulated. Do not use for farming decisions.","Training data are generated, not measured field harvests.","Interval coverage applies to the synthetic test set only."]};
}
