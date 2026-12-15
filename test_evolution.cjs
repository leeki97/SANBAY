const fs=require("fs"),assert=require("node:assert/strict");
const data={code:"VVTX",sites:{VVTX:{code:"VVTX",terrain:"valley_basin"}}};
const ok=Number.isFinite,wind=x=>x/3.6,wu=()=>"m/s",stamp=s=>s.slice(11),date=s=>s.slice(5,10);
const diff=(a,b)=>(Date.parse(a+"Z")-Date.parse(b+"Z"))/3600000;
eval(fs.readFileSync("panel/synoptic.js","utf8")+`
function run(now,old={},hours=6,local={}){
 data.regional={};
 const rows=Array.from({length:6},(_,i)=>{
  const stamp="2026-07-14T0"+i+":00";
  data.regional[stamp]={p:1008,...now};
  if(i<hours)data.regional[stamp.replace("14T","13T")]={p:1009,...old};
  return {stamp,wx:"",...local};
 });
 const q=synStats(rows);
 assert(!/undefined|NaN|Infinity/.test(q.title+briefReason(q)+supportPanel(q)));
 return Object.fromEntries(q.spatial.matches.map(m=>[m.id,m]));
}
const tr={troughEW:1.5,troughEWAxis:16};
assert(run(tr,{troughEW:1,troughEWAxis:16}).troughEW.trend.includes("tăng"));
assert(run(tr,{...tr,troughEWAxis:21}).troughEW.trend.includes("21°B → 16°B"));
assert(!run(tr,{...tr,troughEWAxis:21},4).troughEW.trend);
assert(!run(tr,{troughEW:1}).troughEW.trend);
const moist={rh850:85,conv:1,w700:.08,rh700:80,div850:-1};
assert(run({...moist,confluent:2,div200:1}).band.title.includes("phân kỳ"));
assert(!run({...moist,confluent:2,div200:null}).band.title.includes("phân kỳ"));
assert(run({...moist,cyclone:2,cycloneAt:[16,106]},{cyclone:1,cycloneAt:[21,106]}).vortex.trend.includes("→"));
assert(!run({cyclone:2,cycloneAt:[16,106]}).vortex.title.includes("ẩm"));
assert(run({high500:11}).high500.supportOnly);
assert(run({div850:-1.5,rh850:90},{div850:-.6}).conv850.trend.includes("tăng"));
assert(run({w700:-.04,rh700:42},{w700:-.09}).subsidence.trend.includes("giảm"));
const sw={...moist,swArea:3,d850:220,s850:6,d700:230,s700:6};
const site={wind_speed_10m:8,wind_direction_10m:220};
assert(run(sw,{},6,site).swWide.title.includes("gió mùa"));
assert(!run({...sw,s700:null},{},6,site).swWide.title.includes("gió mùa"));
assert(run({...moist,d850:90,s850:5,d700:90,s700:5}).east.title.includes("hội tụ"));
assert(run({t2:15,t925:16,t850:17,rh925:91},{},6,{rh:96,wind_speed_10m:3}).inversion.title.includes("850"));
`);

eval(fs.readFileSync("panel/synoptic.js","utf8")+`
const rows=Array.from({length:24},(_,i)=>({stamp:new Date(Date.UTC(2026,11,13,10+i)).toISOString().slice(0,16),wx:""}));
function scenario(count,add={}){
 data.regional={};
 rows.forEach(({stamp},i)=>data.regional[stamp]={p:1012.7,northFlank:+(i<count),northGap:5,ns:2.2,s850:4.5,d850:225,s200:32,d200:270,...add});
 return synStats(rows);
}
assert(!scenario(12).background);
assert(scenario(13).background);
assert(scenario(24).title.includes("rìa nam"));
assert(!scenario(24).title.includes("lạnh"));
assert(!scenario(24,{northGap:null}).background);
assert(!scenario(24,{troughEW:1}).background);
`);
