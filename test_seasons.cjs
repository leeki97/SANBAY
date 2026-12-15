const fs=require("fs"),assert=require("node:assert");
const data={regional:{}},ok=Number.isFinite,wu=()=>"m/s",wind=n=>n/3.6;
const date=s=>s.slice(8,10)+"/"+s.slice(5,7),stamp=s=>s.slice(11),
 diff=(a,b)=>(Date.parse(a+"Z")-Date.parse(b+"Z"))/3600000;
eval(fs.readFileSync("panel/synoptic.js","utf8")+`
const codes=climateAreas.flatMap(a=>a[1].split(" "));
assert.equal(codes.length,22);
assert.equal(new Set(codes).size,22);
for(const [,,z] of climateAreas)for(let m=1;m<=12;m++)assert(seasonalFocus[seasonAt(z,m)]);
function sample(code,terrain,month,fields,local={}){
 data.code=code;data.sites={[code]:{code,terrain}};data.regional={};
 const rs=Array.from({length:6},(_,i)=>({stamp:"2026-"+month+"-12T0"+i+":00",wx:"",...local}));
 for(const r of rs)data.regional[r.stamp]={p:1010,...fields};
 return synStats(rs);
}
const two={troughEW:1,ns:3,s850:6,d850:30};
assert.equal(sample("VVTX","valley_basin","12",two).context.main.id,"high");
assert.equal(sample("VVTX","valley_basin","06",two).context.main.id,"troughEW");
assert.equal(sample("VVTX","valley_basin","12",two,{wx:"Dông"}).context.main.id,"troughEW");
const moist={rh:96,t:17,td:16.4,spread:.6,wind_speed_10m:4,cloud_cover_low:95,wx:"Sương mù"};
const inv={t2:17,t925:19,rh925:97,s200:40,d200:270};
const valley=sample("VVTX","valley_basin","02",inv,moist);
assert.equal(valley.context.main.id,"inversion");
assert.equal(valley.context.other[0].id,"jet");
assert(valley.context.lines[0].includes("chỗ trũng"));
assert(!sample("VVTX","valley_basin","02",inv,{...moist,wind_speed_10m:15}).context.lines.length);
assert(sample("VVPL","highland","06",{},moist).context.lines[0].includes("địa hình cao"));
assert(sample("VVNB","delta","03",{},moist).context.lines[0].includes("đồng bằng")||rolePanel(sample("VVNB","delta","03",{},moist)).includes("Đồng bằng"));
assert(sample("VVPC","coastal","12",{},{...moist,wind_direction_10m:90}).context.lines[0].includes("biển"));
assert(!sample("VVPC","coastal","12",{},{...moist,wind_direction_10m:270}).context.lines.length);
assert(!sample("VVTX","valley_basin","12",{}).context.main);
const jet=sample("VVTS","delta","05",{s200:40,d200:270});
assert(!jet.context.main&&jet.context.other[0].id==="jet");
assert(!jet.title.includes("200 hPa"));
const windJet=sample("VVTX","valley_basin","12",{s200:38,d200:270,d850:180,s850:5,ns:2.2});
assert(windJet.title.includes("Nam")&&!windJet.title.includes("200 hPa"));
assert(briefReason(windJet).includes("6/6"));
assert(!windJet.context.main);
assert(briefReason(jet).includes("Chưa thấy"));
assert(!briefReason(valley).includes("undefined"));
`);
