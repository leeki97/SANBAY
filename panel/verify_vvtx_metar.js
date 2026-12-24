"use strict";
// Usage: node panel/verify_vvtx_metar.js /private/matched_vvtx.json 2026-12-20T00:00:00Z
// Input: array of causally matched rows, all ISO timestamps with explicit UTC offsets.
// Each row: {target,issue,captured,lead,baseline,ceil,hour,rain,spread,prior,prev,actual}.
// prior/prev/actual: {code,observed,visibility_m,ceiling_ft,ceiling_state}.
// Use the same archived model for every comparison. No private reports included in this repo.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const src=fs.readFileSync(__dirname+"/app.js","utf8"),ctx=vm.createContext({ok:Number.isFinite});
vm.runInContext(src.slice(src.indexOf("function siteVisBase"),src.indexOf("const qcFog")),ctx);
const rows=JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
const cut=Date.parse(process.argv[3]);assert.ok(Number.isFinite(cut),"Supply an ISO cutoff timestamp");
const valid=Number.isFinite,cap=x=>x===9999?10000:Math.min(x,10000);
const known=o=>o.ceiling_state==="bkn_ovc"||o.ceiling_state==="no_reported_ceiling";
const seen=new Set();
for(const r of rows){
 const t=Date.parse(r.target),i=Date.parse(r.issue),c=Date.parse(r.captured);
 assert.ok(c<=i&&i<t&&t-i===3600000*r.lead&&Date.parse(r.prior.observed)===i&&Date.parse(r.actual.observed)===t);
 assert.ok(r.prior.code==="VVTX"&&r.actual.code==="VVTX");
 const key=r.target+"/"+r.lead;assert.ok(!seen.has(key));seen.add(key);
 if(r.prev)assert.ok(r.prev.code==="VVTX"&&Date.parse(r.prev.observed)===i-3600000);
}
function stats(rows,observed,predicted,thresholds,allowNone=false){
 const n=rows.filter(r=>valid(predicted(r))&&(valid(observed(r))||allowNone));
 const numeric=n.filter(r=>valid(observed(r)));
 const err=numeric.map(r=>predicted(r)-observed(r));
 const result={n:n.length,n_numeric:numeric.length,mae:err.length?Math.round(err.reduce((a,b)=>a+Math.abs(b),0)/err.length):null};
 for(const th of thresholds){
  let hits=0,misses=0,falseAlarms=0,correctNegatives=0;
  for(const r of n){
   const o=valid(observed(r))&&observed(r)<th,p=predicted(r)<th;
   if(o&&p)hits++;else if(o)misses++;else if(p)falseAlarms++;else correctNegatives++;
  }
  result[th]={hits,misses,falseAlarms,correctNegatives};
 }
 return result;
}
const report={};
for(const [name,select] of [["development",r=>Date.parse(r.target)<cut],["holdout",r=>Date.parse(r.issue)>=cut]]){
 report[name]={};
 for(const lead of [.5,1]){
  const selected=rows.filter(r=>r.lead===lead&&select(r));
  const vis=selected.filter(r=>valid(r.actual.visibility_m)&&valid(r.prior.visibility_m)&&valid(r.baseline));
  const o=r=>cap(r.actual.visibility_m);
  const v=r=>cap(r.baseline);
  const old=r=>ctx.localVisibility(r.prior.visibility_m,r.baseline,Math.ceil(lead),"VVTX",r.hour,r.prev?.visibility_m??null,r.rain,r.spread);
  const n=r=>ctx.vvtxVisNowcast(r.baseline,r.prior.visibility_m,lead);
  const ceil=selected.filter(r=>known(r.actual)&&r.prior.ceiling_state==="bkn_ovc"&&valid(r.prior.ceiling_ft)&&valid(r.ceil));
  const co=r=>r.actual.ceiling_ft;
  report[name][lead]={visibility:{model:stats(vis,o,v,[3000,1000]),old:stats(vis,o,old,[3000,1000]),new:stats(vis,o,n,[3000,1000])},ceiling:{model:stats(ceil,co,r=>r.ceil,[3000,1000],true),new:stats(ceil,co,r=>ctx.vvtxCeilingNowcast(r.ceil,r.prior.ceiling_ft,lead),[3000,1000],true)}};
 }
}
console.log(JSON.stringify(report,null,2));
