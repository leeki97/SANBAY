"use strict";
const compass=["Bắc","Đông Bắc","Đông","Đông Nam","Nam","Tây Nam","Tây","Tây Bắc"];
const numVN=(x,n=1)=>ok(x)?x.toFixed(n).replace(".",","):"—";
const synTime=r=>stamp(r.stamp).slice(0,2)+"h";
const synRange=rs=>synTime(rs[0])+(rs.length>1?"–"+synTime(rs.at(-1)):"");

function synStats(rs,expected=rs.length){
 const reg=data.regional||{}, points=rs.map(r=>reg[r.stamp]||{});
 const minimum=Math.ceil(expected/2);
 function avg(vals){
  const xs=vals.filter(ok);
  return xs.length>=minimum?xs.reduce((a,b)=>a+b,0)/xs.length:null;
 }
 const mean=k=>avg(points.map(p=>p[k]));
 function delta(k){
  return avg(rs.map((r,i)=>{
   const prev=new Date(Date.parse(r.stamp+"Z")-86400000).toISOString().slice(0,16);
   const a=points[i][k],b=reg[prev]?.[k];
   return ok(a)&&ok(b)?a-b:null;
  }));
 }
 function flow(level){
  const speeds=[],dirs=[];
  for(const p of points){
   const s=p["s"+level],d=p["d"+level];
   if(ok(s)&&ok(d)&&(p["coherence"+level]??1)>=.65){speeds.push(s);dirs.push(d*Math.PI/180)}
  }
  if(speeds.length<minimum)return {text:"thiếu gió",dir:""};
  const v=avg(speeds),x=avg(dirs.map((d,i)=>speeds[i]*Math.cos(d))),y=avg(dirs.map((d,i)=>speeds[i]*Math.sin(d)));
  const dir=v<1?"yếu":Math.hypot(x,y)<.65*v?"đổi hướng":compass[(Math.round(Math.atan2(y,x)*4/Math.PI)+8)%8];
  return {dir,text:dir+" "+numVN(wind(v*3.6))+" "+wu()};
 }
 const p=mean("p"),dp=delta("p"),t=mean("t850"),dt=delta("t850"),f=flow(850),f7=flow(700),f5=flow(500);
 const ns=mean("ns"),ew=mean("ew"),rh=mean("rh850"),mid=mean("rh700"),w=mean("w700"),conv=mean("conv"),z=mean("z500"),dz=mean("zDiff");
 const together=points.filter(lifting).length;
 const spatial=spatialSummary(rs,points,reg,expected);
 return identify(rs,{spatial,speed850:mean("s850"),dns:delta("ns"),p,dp,t,dt,f,f7,f5,ns,ew,rh,mid,w,conv,z,dz,together,
   wideGap:mean("northGap"),oldGap:mean("oldGap"),eastBias:mean("eastBias"),oldBias:mean("oldBias"),
   f925:flow(925),rh925:mean("rh925"),t925:mean("t925"),adv:mean("advrh925"),at925:mean("advt925"),
   f200:flow(200),div:mean("div200"),count:points.filter(q=>ok(q.p)).length});
}
const lifting=p=>p.conv>=.5&&p.w700>=.03&&p.rh700>=70;
// Compare like-for-like diagnostics at the same local hour, 24 h apart.
// A change in one field is not a track or a change of cyclone category.
function describeEvolution(m,reg,n){
 const fields={
  vortex:["cyclone",.5,"Độ sâu vùng thấp"],anti:["anticyclone",.5,"Độ nhô vùng cao"],
  troughEW:["troughEW",.5,"Độ sâu rãnh"],troughNS:["troughNS",.5,"Độ sâu rãnh"],
  monsoonTrough:["troughEW",.5,"Độ sâu rãnh"],heat:["westDeficit",.5,"Chênh áp Đông–Tây"],
  low:["upperLow",10,"Độ sâu rãnh 500 hPa"],ridge:["upperHigh",10,"Độ nhô sống 500 hPa"],
  easternRidge:["riseEast500",10,"Độ dốc mặt 500 hPa"],high500:["high500",10,"Độ nhô vùng cao"],
  band:["div850",.3,"Hội tụ 850 hPa",-1],conv850:["div850",.3,"Hội tụ 850 hPa",-1],
  lift:["w700",.02,"Dòng lên 700 hPa"],east:["w700",.02,"Dòng lên 700 hPa"],
  subsidence:["w700",.02,"Dòng giáng 700 hPa",-1],div:["div200",.3,"Phân kỳ 200 hPa"],
  inversion:["inv",.5,"Chênh nhiệt 925 hPa và 2 m"],jet:["s200",3,"Tốc độ gió 200 hPa"],
  se:["s925",1,"Tốc độ gió 925 hPa"],dryWest:["rh850",5,"Độ ẩm 850 hPa"],
  moist:["rh850",5,"Độ ẩm 850 hPa"],eastPressure:["eastBias",1,"Chênh áp Đông–Tây"],
  cold:["t850",1.5,"Nhiệt độ 850 hPa"],shift:["t850",1.5,"Nhiệt độ 850 hPa"],
  high:["ns",.5,"Chênh áp Bắc–Nam"],possibleNorth:["ns",.5,"Chênh áp Bắc–Nam"],
  fade:["northGap",1,"Chênh áp 26°B–16°B"]
 };
 const [key,limit,label,sign=1]=fields[m.id]||["s850",1,"Tốc độ gió 850 hPa"];
 const metric=p=>key==="inv"?(ok(p.t925)&&ok(p.t2)?p.t925-p.t2:null):p[key];
 const pairs=m.hits.map(t=>[t,reg[t],reg[new Date(Date.parse(t+"Z")-86400000).toISOString().slice(0,16)]])
  .filter(([,p,b])=>p&&b&&ok(p.p)&&ok(b.p));
 const reliable=a=>a.length>=Math.max(2,Math.ceil(.75*m.hits.length),Math.floor(n/2)+1)&&a.some(([t],i)=>i&&diff(t,a[i-1][0])===1);
 const trough=key==="troughEW"||key==="troughNS",closed=["cyclone","anticyclone"].includes(key);
 const position=p=>trough?p[key+"Axis"]:p[key+"At"];
 const valid=p=>trough?ok(position(p)):Array.isArray(position(p))&&position(p).length===2&&position(p).every(ok);
 const same=(p,b)=>valid(p)&&valid(b)&&String(position(p))===String(position(b));
 if(trough||closed){
  const shifts=pairs.filter(([,p,b])=>valid(p)&&valid(b)&&p[key]>=limit&&b[key]>=(closed?1:limit)&&!same(p,b));
  if(reliable(shifts)&&new Set(shifts.map(([,p,b])=>position(b)+">"+position(p))).size===1){
   const [,p,b]=shifts[0];
   const loc=a=>trough?position(a)+(key==="troughEW"?"°B":"°Đ"):position(a).join("°B, ")+"°Đ";
   m.trend="Vị trí dấu hiệu trên lưới "+loc(b)+" → "+loc(p);
   m.reason+=" "+m.trend+" so với 24 giờ trước. Chưa xác nhận quỹ đạo.";
   return;
  }
 }
 const usable=pairs.filter(([,p,b])=>ok(metric(p))&&ok(metric(b))&&(!(trough||closed)||same(p,b)));
 if(!reliable(usable))return;
 for(const k of [1,-1,0]){
  const group=usable.filter(([,p,b])=>{
   const delta=sign*(metric(p)-metric(b));
   return k?k*delta>=limit:Math.abs(delta)<limit;
  });
  if(!reliable(group))continue;
  m.trend=label+(k>0?" tăng":k<0?" giảm":" ít thay đổi");
  m.reason+=" "+m.trend+" so với cùng giờ hôm trước ở "+group.length+"/"+m.hits.length+" mốc đạt tiêu chí.";
  return;
 }
}

function spatialSummary(rs,points,reg,n){
 const need=Math.max(2,Math.floor(n/2)+1);
 const previous=rs.map(r=>reg[new Date(Date.parse(r.stamp+"Z")-86400000).toISOString().slice(0,16)]||{});
 const matches=[];
 const sustained=times=>times.length>=need&&times.some((t,i)=>i&&diff(t,times[i-1])===1);
 const timesFor=test=>rs.filter((r,i)=>ok(points[i].p)&&test(points[i],previous[i])).map(r=>r.stamp);
 function add(id,title,reason,test,layer=false){
  const hits=[];
  for(let i=0;i<rs.length;i++)if(ok(points[i].p)&&test(points[i],rs[i],previous[i]))hits.push(rs[i].stamp);
  if(sustained(hits))
   matches.push({id,title,reason,hits,layer});
 }
 const dir=(p,l)=>(p["coherence"+l]??1)>=.65&&p["s"+l]>=1&&ok(p["d"+l])?compass[Math.round(p["d"+l]/45)%8]:"";
 const ne=p=>["Bắc","Đông Bắc"].includes(dir(p,850));
 const falling=p=>p.oldGap>=3&&p.northGap>=1&&p.northGap<=p.oldGap-1&&ok(p.northChange)&&p.northChange<=-1;
 const coldPulse=(p,b)=>ok(p.p)&&ok(b.p)&&ok(p.t850)&&ok(b.t850)&&p.p-b.p>=1.5&&b.t850-p.t850>=1.5&&ne(p)&&p.ns>=1;
 add("cold","Không khí lạnh tăng cường","Áp tăng ≥1,5 hPa, nhiệt độ 850 hPa giảm ≥1,5 °C so với 24 giờ trước, gió Bắc hoặc Đông Bắc và chênh áp Bắc–Nam ≥1 hPa.",
  (p,r,b)=>coldPulse(p,b));
 for(const [k,axis] of [["troughEW","Đông–Tây"],["troughNS","Bắc–Nam"]])
  add(k,"Rãnh áp thấp hướng "+axis,"Ba điểm liên tiếp có áp suất thấp hơn hai bên ít nhất 0,5 hPa.",p=>p[k]>=.5);
 add("heat","Áp thấp nóng phía Tây","Phía Tây có áp thấp hơn ≥2 hPa, nhiệt độ 2 m ≥32 °C và 850 hPa ≥20 °C. Sân bay nóng, RH ≤70%, gió từ cung Nam đến Tây Tây Bắc.",
  (p,r)=>p.westDeficit>=2&&p.westT2>=32&&p.westT850>=20&&p.ew>=1&&["Tây","Tây Nam"].includes(dir(p,850))&&r.t>=32&&ok(r.rh)&&r.rh<=70&&r.wind_direction_10m>=180&&r.wind_direction_10m<=295&&r.wind_speed_10m>=3.6);
 add("fade","Ảnh hưởng áp cao phía Bắc suy yếu","Áp ở 26°B và chênh áp 26°B–16°B cùng giảm ≥1 hPa trong 24 giờ. Áp trong ô cũng giảm.",
  (p,r,b)=>falling(p)&&p.ns>=1&&ok(b.p)&&p.p<b.p);
 add("high","Rìa nam áp cao phía Bắc","Phía Bắc cao hơn phía Nam ≥2 hPa và có gió Bắc hoặc Đông Bắc ở 850 hPa.",p=>p.ns>=2&&ne(p));
 add("moist","Rìa tây nam vùng áp cao, gió Đông đến Đông Nam ẩm","Áp cao hơn phía Bắc và phía Đông, RH ở 850 hPa ≥80%.",p=>p.ns>=2&&p.ew>0&&p.rh850>=80&&["Đông","Đông Nam"].includes(dir(p,850)));
 add("east","Nhiễu động trong đới gió Đông","Gió Đông ở cả 850 và 700 hPa đồng thời có hội tụ ẩm và dòng lên.",p=>lifting(p)&&dir(p,850)==="Đông"&&dir(p,700)==="Đông");
 add("sw","Gió Tây Nam ẩm ở mặt đất và 850 hPa","Gió 10 m trong cung 195–265° từ 1 m/s, gió Tây Nam ở 850 hPa và RH tầng này ≥80%. Chưa xác định quy mô gió mùa.",
  (p,r)=>dir(p,850)==="Tây Nam"&&p.rh850>=80&&r.wind_direction_10m>=195&&r.wind_direction_10m<=265&&r.wind_speed_10m>=3.6);
 add("se","Gió Đông Nam ẩm ở 925 hPa","Hướng 95–165°, tốc độ ≥2 m/s và RH ≥80%.",p=>p.d925>=95&&p.d925<=165&&p.s925>=2&&p.rh925>=80,true);
 add("lift","Hội tụ ẩm và dòng lên ở 700 hPa","RH ≥70%, dòng lên ≥0,03 m/s, hội tụ ≥0,5 × 10⁻⁵ s⁻¹.",lifting,true);
 add("low","Rãnh thấp ở 500 hPa","Dấu hiệu rãnh thấp dựa trên độ cao địa thế vị thấp hơn hai bên ≥10 m trên hai vĩ tuyến kề nhau.",p=>p.upperLow>=10,true);
 add("ridge","Sống cao ở 500 hPa","Dấu hiệu sống cao dựa trên độ cao địa thế vị cao hơn hai bên ≥10 m trên hai vĩ tuyến kề nhau.",p=>p.upperHigh>=10,true);
 add("div","Phân kỳ ở 200 hPa","Phân kỳ trung bình ô ≥0,5 × 10⁻⁵ s⁻¹.",p=>p.div200>=.5,true);
 const find=id=>matches.find(x=>x.id===id);
 const convergence=p=>ok(p.div850)&&p.div850<=-.5;
 const humidBand=p=>p.confluent>=2&&convergence(p)&&p.rh850>=80&&lifting(p);
 const monsoonTrough=p=>humidBand(p)&&p.troughEW>=.5&&p.monsoonShear>=2;
 const rotation=(id,key,title,reason)=>{
  add(id,title,reason,p=>p[key]>=1);
  const m=find(id);
  if(m){
   const locations=[...new Set(points.filter((p,i)=>m.hits.includes(rs[i].stamp)&&p[key+"At"]).map(p=>p[key+"At"].join("°B, ")+"°Đ"))];
   if(locations.length)m.reason+=" Điểm lưới liên quan · "+locations.join(" và ")+".";
  }
 };
 rotation("vortex","cyclone","Vùng áp thấp có hoàn lưu xoáy ở 850 hPa","Áp thấp hơn bốn điểm kề ít nhất 1 hPa, gió ở cả bốn phía có thành phần xoáy ngược chiều kim đồng hồ. Không đủ căn cứ phân loại áp thấp nhiệt đới hay bão.");
 rotation("anti","anticyclone","Vùng áp cao có hoàn lưu nghịch ở 850 hPa","Áp cao hơn bốn điểm kề ít nhất 1 hPa, gió ở bốn phía có thành phần xoáy theo chiều kim đồng hồ.");
 add("monsoonTrough","Rãnh thấp có cấu trúc giống rãnh gió mùa","Rãnh Đông–Tây kèm gió Tây Nam ở phía nam và Đông Bắc ở phía bắc trên ít nhất hai kinh tuyến. Tầng 850 hPa ẩm, hội tụ và có dòng lên ẩm ở 700 hPa.",monsoonTrough);
 add("band","Dải hội tụ ẩm tầng thấp","Gió từ hai phía Bắc và Nam gặp nhau trên ít nhất hai kinh tuyến, RH 850 hPa ≥80%, có hội tụ ở 850 và 700 hPa cùng dòng lên ẩm. Chưa xác định được dải hội tụ nhiệt đới.",humidBand);
 add("swWide","Đới gió Tây Nam ẩm diện rộng","Gió Tây Nam ≥3 m/s ở ít nhất hai trong ba điểm trên mỗi hàng vĩ độ. Cùng lúc gió tại sân bay từ 195–265° và RH 850 hPa ≥80%. Phù hợp với dòng gió mùa Tây Nam, chưa xác nhận đợt gió mùa.",
  (p,r)=>p.swArea>=2&&dir(p,850)==="Tây Nam"&&p.rh850>=80&&r.wind_direction_10m>=195&&r.wind_direction_10m<=265&&r.wind_speed_10m>=3.6);
 add("neWide","Đới gió Bắc đến Đông Bắc diện rộng","Gió từ 0–80° đạt ít nhất 3 m/s ở hai điểm trở lên trên mỗi hàng vĩ độ. Chưa thể suy ra một đợt lạnh mới chỉ từ hướng gió.",
  p=>p.neArea>=2&&ne(p)&&p.ns>=1);
 add("eastWide","Đới gió Đông ẩm tầng thấp","Gió Đông diện rộng ở 850 hPa với RH ≥80%, cùng hướng ở 700 hPa. Chưa xác nhận sóng Đông chỉ từ hướng gió.",
  p=>p.eastArea>=2&&dir(p,850)==="Đông"&&p.rh850>=80&&dir(p,700)==="Đông");
 add("shift","Đới chuyển gió kèm lạnh đi ở 850 hPa","So với cùng giờ hôm trước, gió chuyển từ cung Nam sang Bắc hoặc Đông Bắc, nhiệt độ 850 hPa giảm ≥2 °C, áp tăng ≥1,5 hPa và có hội tụ tầng thấp. Chưa định vị được front lạnh.",
  (p,r,b)=>["Nam","Đông Nam","Tây Nam"].includes(dir(b,850))&&ne(p)&&ok(b.t850)&&ok(p.t850)&&b.t850-p.t850>=2&&ok(b.p)&&p.p-b.p>=1.5&&convergence(p));
 add("dryWest","Gió Tây đến Tây Nam khô nóng","Sân bay có gió từ 210–290°, tốc độ từ 2 m/s, nhiệt độ ≥32 °C, RH ≤60%, gió Tây hoặc Tây Nam và RH ≤55% ở 850 hPa. Cần số liệu hai sườn núi để xác nhận hiệu ứng phơn.",
  (p,r)=>["Tây","Tây Nam"].includes(dir(p,850))&&ok(p.rh850)&&p.rh850<=55&&r.wind_direction_10m>=210&&r.wind_direction_10m<=290&&r.wind_speed_10m>=7.2&&r.t>=32&&ok(r.rh)&&r.rh<=60,true);
 add("conv850","Hội tụ gió ẩm ở 850 hPa","Hội tụ từ 0,5 × 10⁻⁵ s⁻¹ và RH từ 80%. Cần xem thêm độ ẩm và dòng lên ở 700 hPa.",p=>convergence(p)&&p.rh850>=80,true);
 add("inversion","Nghịch nhiệt và ẩm sát mặt đất","Nhiệt độ 925 hPa cao hơn nhiệt độ 2 m trung bình ô ít nhất 0,5 °C. RH 925 hPa ≥80%, tại sân bay RH ≥90% và gió dưới 3 m/s. Chưa thể kết luận có sương mù.",
  (p,r)=>ok(p.t925)&&ok(p.t2)&&p.t925-p.t2>=.5&&p.rh925>=80&&r.rh>=90&&ok(r.wind_speed_10m)&&r.wind_speed_10m<10.8,true);
 add("subsidence","Không khí khô và chuyển động giáng ở 700 hPa","RH 700 hPa dưới 60% và tốc độ đi xuống từ 0,03 m/s. Chưa loại trừ mây thấp.",
  p=>ok(p.rh700)&&p.rh700<60&&ok(p.w700)&&p.w700<=-.03,true);
 add("easternRidge","Độ cao mặt 500 hPa tăng về phía Đông","Độ cao tăng ít nhất 10 m mỗi 5° kinh tuyến trên hai dải vĩ độ, gió có thành phần từ phía Nam. Có thể ở rìa tây vùng cao trên cao, chưa đủ trường để khẳng định áp cao cận nhiệt đới.",
  p=>p.riseEast500>=10&&["Nam","Đông Nam","Tây Nam"].includes(dir(p,500)),true);
 add("jet","Đới gió mạnh ở 200 hPa","Gió trung bình ô từ 30 m/s và có hướng nhất quán. Cần lát cắt gió rộng hơn để định vị trục dòng xiết.",
  p=>p.s200>=30&&!!dir(p,200),true);
 add("high500","Vùng cao có hoàn lưu nghịch ở 500 hPa","Độ cao ở điểm phía Đông cao hơn cả bốn điểm kề từ 10 m, gió xoáy thuận chiều kim đồng hồ. Có thể liên quan áp cao cận nhiệt đới, chưa xác định được phạm vi của hệ thống.",
  p=>p.high500>=10,true);
 if(find("high")){
  for(const sign of [1,-1]){
   const trend=points.flatMap((p,i)=>{
    const b=previous[i];
    return find("high").hits.includes(rs[i].stamp)&&ok(b.p)&&ok(b.ns)&&sign*(p.p-b.p)>=1.5&&sign*(p.ns-b.ns)>=.5?[rs[i].stamp]:[];
   });
   if(sustained(trend)){
    find("high").title+=sign>0?" mạnh lên":" suy yếu";
    find("high").reason+=" Áp và chênh áp Bắc–Nam cùng "+(sign>0?"tăng":"giảm")+" ít nhất 1,5 và 0,5 hPa trong 24 giờ ở "+trend.length+"/"+n+" mốc.";
   }
  }
 }
 if(find("high")){
  const stable=timesFor((p,b)=>ne(p)&&p.ns>=2&&ok(b.p)&&ok(b.ns)&&Math.abs(p.p-b.p)<1.5&&Math.abs(p.ns-b.ns)<.5);
  if(sustained(stable)){
   find("high").title+=" duy trì tương đối ổn định";
   find("high").reason+=" Trong "+stable.length+"/"+n+" giờ, biến áp 24 giờ dưới 1,5 hPa và biến đổi chênh áp Bắc–Nam dưới 0,5 hPa về trị tuyệt đối.";
  }
 }
 // Distinguish the pressure pattern from the thermal history of a cold surge.
 const eastShift=p=>ok(p.oldBias)&&p.oldBias<=0&&p.eastBias>=1&&p.eastBias-p.oldBias>=1.5&&p.ew>0;
 const eastWind=p=>["Đông","Đông Nam"].includes(dir(p,850));
 const fade=find("fade");
 const eastNote=" Trên 26°B, áp phía Đông chuyển từ không cao hơn phía Tây sang cao hơn ít nhất 1 hPa. Chưa định vị được tâm áp.";
 const joint=fade?.hits.filter(t=>eastShift(reg[t]))||[];
 const coldHours=(fade?.hits||[]).filter(t=>{
  const before=h=>reg[new Date(Date.parse(t+"Z")-h*3600000).toISOString().slice(0,16)]||{};
  const p=reg[t],b=before(24);
  const mid=before(12);
  const pulse=coldPulse(mid,b)&&mid.p>p.p?mid:coldPulse(b,before(48))?b:null;
  return pulse&&ok(p.t850)&&p.t850-pulse.t850>=1.5&&
   (eastWind(p)||(ne(p)&&p.s850<=pulse.s850-1)||ok(p.s850)&&p.s850>=0&&p.s850<1);
 });
 const both=coldHours.filter(t=>eastShift(reg[t])&&eastWind(reg[t]));
 if(sustained(coldHours)){
  const combined=sustained(both);
  fade.hits=combined?both:coldHours;
  fade.title="Không khí lạnh suy yếu"+(combined?", áp cao lệch Đông":"");
  fade.provisional=true;
  fade.short="Sau dấu hiệu lạnh tăng cường, áp giảm và nhiệt độ 850 hPa tăng lại ít nhất 1,5 °C. "+(combined?"Gió chuyển sang Đông hoặc Đông Nam, áp cao hơn về phía Đông.":"Gió Bắc hoặc Đông Bắc yếu đi hoặc đổi hướng.");
  fade.reason+=" "+fade.short+(combined?eastNote:"");
  fade.coldHistory=true;
 }else if(sustained(joint)){
  fade.hits=joint;
  fade.title+=", vùng khí áp cao lệch về phía Đông";
  fade.reason+=eastNote;
  fade.short="Áp phía Bắc giảm, phía Đông chuyển sang cao hơn phía Tây. Chưa đủ căn cứ về diễn biến không khí lạnh.";
 }else if(!fade){
  add("eastPressure","Vùng khí áp cao phía Bắc lệch Đông","Gió Đông hoặc Đông Nam ở 850 hPa, chênh áp 26°B–16°B từ 3 hPa."+eastNote,
   p=>eastShift(p)&&p.ns>=1&&p.northGap>=3&&eastWind(p));
  if(find("eastPressure"))find("eastPressure").provisional=true;
 }
 // A northern pressure gradient by itself does not locate a high.
 // Missing low-level winds allow a tentative diagnosis, opposing winds do not.
 const north=timesFor(p=>p.ns>=2&&p.northGap>=3&&(!ok(p.d850)||!ok(p.s850)||p.s850<1)&&
  (!ok(p.d925)||!ok(p.s925)||p.s925<1||["Bắc","Đông Bắc","Đông"].includes(dir(p,925))));
 if(sustained(north)&&!matches.some(m=>!m.layer)){
  matches.push({id:"possibleNorth",title:"Rìa nam vùng áp cao phía Bắc",tentative:true,layer:false,hits:north,
   reason:"Chênh áp Bắc–Nam trong ô đạt từ 2 hPa, đồng thời áp trung bình ở 26°B cao hơn ở 16°B ít nhất 3 hPa. Hai dấu hiệu đều từ trường áp, chưa có gió 850 hPa đủ rõ để kiểm chứng."});
 }
 if(find("fade")&&find("high")){
  const high=find("high");
  if(high.title.includes("mạnh lên")||high.title.includes("ổn định")){
   high.title="Rìa nam áp cao phía Bắc";
   high.reason="Chênh áp và gió trong ô phù hợp với rìa nam áp cao, nhưng xu thế tại ô khác với toàn vùng phía Bắc.";
  }
 }
 if(find("troughEW")&&find("troughNS")){
  find("troughEW").title=find("troughNS").title="Vùng áp thấp tương đối, chưa rõ trục rãnh";
 }
 // More specific diagnoses replace only their own constituent signals.
 const subsumes={monsoonTrough:["band","troughEW","conv850"],band:["conv850"],swWide:["sw"],cold:["neWide"],east:["eastWide"],high:["neWide"],heat:["dryWest"]};
 const priority=["vortex","anti","monsoonTrough","cold","shift","heat","troughEW","troughNS","fade","high","moist","band","east","swWide","sw","neWide","eastWide","possibleNorth"];
 const rank=m=>priority.includes(m.id)?priority.indexOf(m.id):100;
 matches.sort((a,b)=>Number(a.layer)-Number(b.layer)||b.hits.length-a.hits.length||rank(a)-rank(b));
 for(let i=matches.length-1;i>=0;i--){
  const m=matches[i];
  if(matches.some(other=>subsumes[other.id]?.includes(m.id)&&m.hits.every(t=>other.hits.includes(t)))){
   matches.splice(i,1);continue;
  }
  if(["monsoonTrough","easternRidge","shift"].includes(m.id))m.provisional=true;
 }
 const measures={
  troughEW:["troughEW","độ sâu rãnh","hPa"],troughNS:["troughNS","độ sâu rãnh","hPa"],
  heat:["westDeficit","chênh áp Đông–Tây","hPa"],low:["upperLow","độ sâu rãnh","m"],ridge:["upperHigh","độ nhô sống cao","m"],
  div:["div200","phân kỳ","× 10⁻⁵ s⁻¹"],lift:["w700","chuyển động lên","m/s"],east:["w700","chuyển động lên","m/s"],
  subsidence:["w700","vận tốc đứng","m/s"],jet:["s200","tốc độ gió","m/s"],se:["s925","tốc độ gió","m/s"],
  easternRidge:["riseEast500","mức tăng độ cao về Đông","m"],inversion:["rh925","độ ẩm","%"],
  band:["rh850","độ ẩm tầng thấp","%"],conv850:["div850","phân kỳ ngang","× 10⁻⁵ s⁻¹"],monsoonTrough:["troughEW","độ sâu rãnh","hPa"],
  vortex:["cyclone","độ sâu áp thấp","hPa"],anti:["anticyclone","độ nhô áp cao","hPa"]
 };
 for(const m of matches){
  const measure=measures[m.id]||(["swWide","neWide","eastWide","sw","dryWest","moist"].includes(m.id)?["s850","tốc độ gió 850 hPa","m/s"]:null);
  if(!measure)continue;
  const [k,label,unit]=measure,idx=rs.flatMap((r,i)=>m.hits.includes(r.stamp)&&ok(points[i][k])?[i]:[]);
  if(!idx.length)continue;
  const avg=a=>a.reduce((t,v)=>t+v,0)/a.length;
  const show=(v,delta=false)=>unit==="m/s"&&k!=="w700"?numVN(wind(v*3.6))+" "+wu():numVN(v,k==="w700"?3:1)+" "+(delta&&unit==="%"?"điểm phần trăm":unit);
  m.value=label[0].toUpperCase()+label.slice(1)+" trung bình "+show(avg(idx.map(i=>points[i][k])))+".";
  const deltas=idx.filter(i=>ok(previous[i][k])&&(!["cyclone","anticyclone"].includes(k)||String(previous[i][k+"At"])===String(points[i][k+"At"]))).map(i=>points[i][k]-previous[i][k]);
  if(!["troughEW","troughNS"].includes(k)&&deltas.length>=Math.ceil(idx.length*.75)){
   const d=avg(deltas);
   m.value+=" So với cùng giờ hôm trước, "+label+(Math.abs(d)<(k==="w700"?.0005:.05)?" gần như không đổi":(d>0?" tăng ":" giảm ")+show(Math.abs(d),true))+" ("+deltas.length+" cặp giờ).";
  }
 }

 // Describe a persistent flow independently of a pressure system or disturbance.
 if(!matches.some(m=>!m.layer)){
  for(const direction of compass){
   const hits=timesFor(p=>dir(p,850)===direction&&dir(p,700)===direction);
   if(!sustained(hits))continue;
   const valid=hits.filter(t=>{
    const p=reg[t];
    return ok(p.conv)&&ok(p.w700)&&ok(p.rh700);
   });
   const joint=valid.filter(t=>lifting(reg[t])).length;
   const reason="Gió "+direction+" cùng xuất hiện ở 850 và 700 hPa trong "+hits.length+"/"+n+" giờ.";
   const limit=direction!=="Đông"?"Hướng gió cho biết đặc điểm hoàn lưu, chưa xác định nguồn gốc khối khí.":
    !valid.length?"Thiếu dữ liệu để đánh giá nhiễu động gió Đông.":
    "Trong "+valid.length+" giờ đủ dữ liệu khi gió Đông xuất hiện ở cả hai tầng, "+(joint?joint+" giờ có":"không giờ nào có")+" đồng thời hội tụ, độ ẩm cao và dòng lên ở 700 hPa. Chưa đủ căn cứ nhận diện nhiễu động gió Đông.";
   matches.unshift({id:"flow",title:"Đới gió "+direction+" ở 850 và 700 hPa",hits,reason:reason+" "+limit,limit,direction});
   break;
  }
 }
 let windOnly;
 if(!matches.some(m=>!upperOnly.has(m.id))){
  for(const direction of compass){
   const hits=timesFor(p=>dir(p,850)===direction);
   if(!sustained(hits))continue;
   const both=timesFor(p=>dir(p,850)===direction&&dir(p,700)===direction);
   windOnly={direction,hits,both:both.length};
   break;
  }
 }
 const change=timesFor((p,b)=>p.ns>=1&&p.northGap>=3&&ok(b.t850)&&ok(p.t850)&&p.t850-b.t850>=1.5&&
  ok(b.rh850)&&ok(p.rh850)&&p.rh850-b.rh850>=5&&p.rh850>=80&&["Bắc","Đông Bắc"].includes(dir(b,850))&&
  ["Đông","Đông Nam"].includes(dir(p,850))&&ok(b.p)&&p.p<b.p);
 for(const m of matches){
  describeEvolution(m,reg,n);
  const joint=test=>m.hits.filter(t=>test(reg[t]));
  const moistLift=joint(p=>p.rh850>=80&&lifting(p));
  if(m.id==="swWide"&&sustained(joint(p=>dir(p,700)==="Tây Nam"&&p.rh700>=70))){
   m.title="Dòng Tây Nam ẩm diện rộng ở 850–700 hPa";
   m.short="Gió Tây Nam xuất hiện ở mặt đất, 850 và 700 hPa. Cần đối chiếu chuỗi dài hơn để xác nhận gió mùa.";
   m.reason+=" "+m.short;
  }
  if(m.id==="band"&&sustained(joint(p=>p.div200>=.5))){
   m.title="Dải hội tụ ẩm kèm phân kỳ trên cao";
   m.short="Gió hội tụ ở tầng thấp, không khí ẩm đi lên ở 700 hPa và phân kỳ ở 200 hPa. Chưa xác nhận dải hội tụ nhiệt đới.";
   m.reason+=" "+m.short;
  }
  if(m.id==="vortex"&&sustained(moistLift)){
   m.title="Vùng áp thấp xoáy kèm dòng lên ẩm";
   m.short="Hoàn lưu xoáy ở 850 hPa kèm hội tụ ẩm ở 700 hPa. Chưa phân loại được bão hay áp thấp nhiệt đới.";
   m.reason+=" "+m.short;
  }
  if(m.id==="east"&&sustained(joint(p=>convergence(p)&&p.rh850>=80))){
   m.title="Nhiễu động gió Đông kèm hội tụ ẩm 850–700 hPa";
   m.short="Gió Đông ở hai tầng kèm hội tụ, độ ẩm cao và dòng lên ở 700 hPa.";
  }
  const moistAscent=sustained(moistLift);
  if(["troughEW","troughNS","monsoonTrough"].includes(m.id)){
   m.short=moistAscent?"Rãnh đi kèm lớp ẩm 850 hPa và hội tụ, dòng lên ẩm ở 700 hPa, thuận lợi cho mây phát triển.":"Trường áp thấp hơn hai phía dọc ít nhất ba điểm lưới. Chưa đủ căn cứ về dòng lên ẩm duy trì.";
  }
  if(["anti","ridge","high500","easternRidge"].includes(m.id)&&sustained(joint(p=>ok(p.w700)&&p.w700<=-.03&&ok(p.rh700)&&p.rh700<60))){
   m.short="Tầng 700 hPa khô, có dòng giáng. Mây đối lưu khó phát triển, vẫn có thể có mây thấp.";
   m.reason+=" "+m.short;
  }
  if(["conv850","lift","sw","eastWide","se","moist"].includes(m.id)&&moistAscent){
   m.short="Lớp ẩm thấp trùng với hội tụ và dòng lên ẩm ở 700 hPa, thuận lợi cho mây phát triển.";
   m.reason+=" "+m.short;
  }
  if(m.id==="neWide"&&sustained(joint(p=>ok(p.advt850)&&p.advt850<=-1))){
   m.short="Dòng Bắc đến Đông Bắc đưa không khí lạnh hơn vào khu vực ở 850 hPa. Chưa đủ xác nhận đợt lạnh mới.";
   m.reason+=" "+m.short;
  }
  if(m.id==="heat"&&sustained(joint(p=>p.advt850>=1)))m.short="Phía Tây nóng, áp thấp hơn phía Đông. Gió đưa không khí ấm đến ở 850 hPa.";
  if(m.id==="dryWest")m.short="Gió Tây khô nóng ở sân bay và tầng thấp. Cần đối chiếu hai sườn núi để xác nhận phơn.";
  if(m.id==="inversion"&&sustained(joint(p=>ok(p.t850)&&p.t850-p.t925>=.5))){
   m.title="Nhiệt độ tăng qua các mực 2 m, 925 và 850 hPa";
   m.short="Nhiệt độ tăng từ mặt đất lên 925 rồi 850 hPa, gió sát đất yếu. Chưa đủ để kết luận có sương mù.";
  }
 }
 const flank=timesFor(p=>p.northFlank===1&&p.northGap>=3&&p.ns>=1);
 return {n,matches,windOnly,flank:sustained(flank)?flank.length:0,modified:sustained(change)?change.length:0,aloftLow:find("low")?.hits.length,aloftHigh:find("ridge")?.hits.length,
  paired:previous.filter((v,i)=>ok(v.p)&&ok(points[i].p)).length};
}
function surfaceSummary(q){
 const gradients=[[q.ns,"Bắc","Nam"],[q.ew,"Đông","Tây"]].filter(a=>ok(a[0]));
 const pressure=ok(q.p)?"Khí áp trung bình quy về mực biển "+numVN(q.p)+" hPa. ":"";
 if(!gradients.length)return {title:"Thiếu chênh áp khu vực",text:pressure+"Thiếu dữ liệu để so sánh khí áp giữa các phía của ô lưới."};
 const [value,positive,negative]=gradients.sort((a,b)=>Math.abs(b[0])-Math.abs(a[0]))[0];
 const high=value>=0?positive:negative,low=value>=0?negative:positive;
 const weak=gradients.length===2&&Math.abs(value)<1;
 const title=weak?"Trường áp ít chênh lệch":Math.abs(value)<.1?"Chưa đủ dữ liệu hai trục":"Khí áp giảm từ "+high+" sang "+low;
 const contrast=gradients.length===2&&!weak?["Bắc–Nam","Đông–Tây"].map((axis,i)=>{const v=i?q.ew:q.ns;return Math.abs(v)<.1?"Chênh áp "+axis+" dưới 0,1 hPa. ":"Phía "+(v>0?axis.split("–")[0]:axis.split("–")[1])+" cao hơn phía "+(v>0?axis.split("–")[1]:axis.split("–")[0])+" "+numVN(Math.abs(v))+" hPa. "}).join(""):weak?"Chênh áp trung bình theo cả hai trục đều dưới 1 hPa. ":Math.abs(value)<.1?"Chênh áp theo trục có dữ liệu dưới 0,1 hPa. ":"Phía "+high+" cao hơn phía "+low+" "+numVN(Math.abs(value))+" hPa. ";
 let why="Chênh áp này cho biết sự phân bố khí áp, chưa đủ để định vị tâm áp hoặc trục rãnh.";
 if(gradients.length<2)why="Thiếu chênh áp theo trục còn lại.";
 else if(weak)why="Chưa thấy dấu hiệu kéo dài của rãnh hoặc tâm áp trong ô lưới.";
 else if(q.ns>=1&&["Nam","Tây Nam"].includes(q.f?.dir))why="Gió 850 hPa có thành phần từ phía Nam, chưa ủng hộ nhận định không khí lạnh tràn xuống.";
 else if(q.ns>=1&&q.ns<2)why="Chênh áp này chưa đủ để kết luận sân bay nằm ở rìa áp cao phía Bắc.";
 else if(q.ns>=2&&!ok(q.wideGap))why="Thiếu chênh áp giữa 26°B và 16°B để đối chiếu với trường áp trong ô.";
 else if(q.ns>=2)why="Chênh áp trong ô và hoàn lưu khu vực chưa cùng đạt tiêu chí rìa áp cao đủ lâu.";
 return {title,text:pressure+contrast+why};
}

function weatherTimeline(rs){
 const events=[];
 for(const name of ["Mưa phùn","Mưa rào","Dông","Sương mờ","Sương mù"]){
  let last;
  for(const r of rs){
   if(!r.wx?.includes(name))continue;
   if(!last||diff(r.stamp,last.end.stamp)!==1||date(r.stamp)!==date(last.end.stamp)){
    last={name,start:r,end:r};events.push(last);
   }else last.end=r;
  }
 }
 const days=new Map();
 for(const e of events.sort((a,b)=>a.start.stamp.localeCompare(b.start.stamp))){
  const d=date(e.start.stamp);
  if(!days.has(d))days.set(d,[]);
  const span=synTime(e.start)+(e.start===e.end?"":"–"+synTime(e.end));
  const groups=days.get(d);
  const prev=groups.at(-1);
  if(prev?.name===e.name)prev.spans.push(span);
  else groups.push({name:e.name,spans:[span]});
 }
 return [...days].map(([d,items])=>"Ngày "+d+" có thể có "+items.map(({name,spans})=>name.toLowerCase()+" lúc "+spans.join(" và ")).join(", ")+".");
}

// Local calendar, evaluated at each valid hour (including month boundaries).
const climateAreas=[
 ["Bắc Bộ","VVMC VVYB VVKP VVNB VNHL VVGL VVCI","N"],
 ["Bắc Trung Bộ","VVTX VVVH VVDH","B"],
 ["Duyên hải Trung Bộ","VVDN VVCA VVPC VVTH VVCR","C"],
 ["Ven biển cực Nam Trung Bộ","VVPR VVPT","D"],
 ["Tây Nguyên","VVPL VVBM","H"],
 ["Nam Bộ","VVBH VVTS VVCT","S"]
];
const seasonRules={
 cold:["Mùa đông","cold high possibleNorth neWide shift fade"],
 spring:["Cuối đông và mùa xuân","moist fade se inversion cold"],
 summer:["Mùa hè","heat dryWest troughEW troughNS band conv850 lift swWide"],
 autumn:["Mùa mưa thu đông","vortex east eastWide moist band monsoonTrough neWide cold"],
 wet:["Mùa mưa","swWide sw band monsoonTrough troughEW conv850 lift"],
 dry:["Mùa khô","neWide high subsidence ridge"],
 transition:["Giao mùa",""]
};
function seasonAt(zone,month){
 if(zone==="S"||zone==="H")return month>=5&&month<=10?"wet":month===4||month===11?"transition":"dry";
 if(zone==="N"||zone==="B"){
  if(zone==="B"&&month>=9&&month<=11)return "autumn";
  if(month===12||month===1||month===11)return "cold";
  if(month>=2&&month<=4)return "spring";
  return month<=9?"summer":"transition";
 }
 if(zone==="D")return month>=9&&month<=11?"autumn":month>=5&&month<=8?"transition":"dry";
 return month>=9?"autumn":month>=5?"summer":month===4?"transition":"dry";
}
const seasonalFocus={
 cold:"Mùa này, dấu hiệu không khí lạnh cần được kiểm chứng bằng biến áp, gió và nhiệt độ 850 hPa.",
 spring:"Gió ẩm tầng thấp kết hợp nghịch nhiệt có thể duy trì mây thấp, sương và mưa phùn.",
 summer:"Khi có rãnh thấp, hội tụ ẩm có thể hỗ trợ mưa dông.",
 autumn:"Dòng ẩm từ biển có thể làm tăng mưa khi gặp hội tụ ven bờ hoặc sườn đón gió.",
 wet:"Dòng Tây Nam ẩm kết hợp hội tụ có thể hỗ trợ mưa dông.",
 dry:"Lớp khô và dòng giáng có thể hạn chế mây đối lưu dù tầng thấp còn ẩm.",
 transition:"Ưu tiên diễn biến gió, nhiệt độ và độ ẩm theo từng khung giờ."
};
const upperOnly=new Set(["high500","jet","div","ridge","low","easternRidge","subsidence"]);
function localContext(rs,spatial){
 const site=data.sites?.[data.code],area=climateAreas.find(a=>a[1].split(" ").includes(data.code));
 if(!site||!area)return null;
 const [region,,zone]=area;
 const terrain=site.terrain;
 const terrainName={valley_basin:"Thung lũng và vùng trũng",delta:"Đồng bằng",coastal:"Ven biển",highland:"Cao nguyên"}[terrain];
 const samples=rs.map(r=>{
  const month=+r.stamp.slice(5,7),hour=+r.stamp.slice(11,13);
  const speed=r.wind_speed_10m,dir=r.wind_direction_10m;
  const wx=r.wx||"",night=hour>=18||hour<8;
  const damp=r.rh>=90&&ok(r.t)&&ok(r.td)&&ok(r.spread)&&r.spread>=0&&r.spread<=2;
  const calm=ok(speed)&&speed>=0&&speed<=7.2;
  const fog=/Sương mù|Sương mờ/.test(wx),low=fog||wx.includes("Mưa phùn")||
   (r.cloud_cover_low>=70&&ok(r.estimated_cloud_base_ft)&&r.estimated_cloud_base_ft<=1000);
  const storm=/Dông|Mưa rào/.test(wx),rain=r.a>0||wx.includes("Mưa");
  const humidEast=(site.code==="VVPT"?dir>=110&&dir<=180:dir>=45&&dir<=135)&&speed>=3.6&&r.rh>=80&&(r.cloud_cover_low>=70||rain||low);
  const hotWest=["B","C"].includes(zone)&&dir>=210&&dir<=290&&speed>=7.2&&r.t>=32&&ok(r.rh)&&r.rh<=60;
  return {stamp:r.stamp,season:seasonAt(zone,month),low,storm,rain,humidEast,hotWest,
    pool:night&&calm&&damp,plateau:damp&&(r.cloud_cover_low>=70||low)};
 });
 const seasons=[...new Set(samples.map(o=>o.season))];
 const byTime=new Map(samples.map(o=>[o.stamp,o]));
 const {matches,n}=spatial;
 const groups=[
  ["low","inversion se moist fade eastPressure high cold eastWide conv850"],
  ["storm","vortex monsoonTrough troughEW troughNS band conv850 lift east shift swWide sw"],
  ["rain","vortex monsoonTrough troughEW troughNS band east eastWide moist conv850 lift swWide sw se"],
  ["hotWest","heat dryWest"],["rain","eastPressure"]
 ];
 const relevant=(m,o)=>groups.some(([key,ids])=>o[key]&&ids.split(" ").includes(m.id));
 for(const m of matches){
  const hit=m.hits.map(t=>byTime.get(t));
  m.supportOnly=upperOnly.has(m.id);
  m.common=hit.filter(o=>relevant(m,o)).length;
  m.seasonal=hit.filter(o=>seasonRules[o.season][1].split(" ").includes(m.id)).length>hit.length/2;
  const coupled=hit.filter(o=>{
   const p=data.regional[o.stamp];
   if(!p)return false;
   if(["low","div","jet"].includes(m.id))return (o.storm||o.rain)&&lifting(p)&&p.rh850>=80;
   if(["high500","ridge","easternRidge","subsidence"].includes(m.id))return o.hotWest&&ok(p.w700)&&p.w700<=-.03;
   return relevant(m,o)&&((o.rain&&lifting(p))||(o.low&&p.rh925>=80)||(o.hotWest&&p.advt850>=1));
  });
  m.coupled=coupled.length;
  m.linked=hit.filter(o=>relevant(m,o)||coupled.includes(o)).map(o=>o.stamp);
  if(m.id==="swWide"&&m.seasonal&&m.title.includes("850–700")){
   m.title="Dòng Tây Nam ẩm phù hợp với gió mùa Tây Nam";
  }
  m.local=hit.filter(o=>(terrain==="coastal"&&o.humidEast&&["moist","eastWide","east","se"].includes(m.id))||
   (["valley_basin","delta"].includes(terrain)&&o.pool&&["inversion","se"].includes(m.id))||
   (terrain==="highland"&&o.plateau&&["inversion","conv850","lift"].includes(m.id))||
   (o.hotWest&&["heat","dryWest"].includes(m.id))).length;
 }
 // Rank only diagnosed signals. Month alone cannot introduce an event.
 matches.sort((a,b)=>Number(a.supportOnly)-Number(b.supportOnly)||
  Number(!!a.tentative)-Number(!!b.tentative)||
  b.common-a.common||b.coupled-a.coupled||b.local-a.local||Number(a.id==="flow")-Number(b.id==="flow")||b.hits.length-a.hits.length||Number(b.seasonal)-Number(a.seasonal));
 const first=matches[0],main=first&&!first.supportOnly?first:null;
 const other=matches.filter(m=>m!==main&&m.title!==main?.title);
 const timed=test=>samples.filter(test);
 const interval=hours=>{
  const runs=[];
  for(const o of hours){
   if(!runs.length||diff(o.stamp,runs.at(-1).at(-1).stamp)!==1||o.stamp.slice(0,10)!==runs.at(-1)[0].stamp.slice(0,10))runs.push([]);
   runs.at(-1).push(o);
  }
  return runs.slice(0,2).map(a=>synRange(a)+" "+date(a[0].stamp)).join(", ")+(runs.length>2?" và "+(runs.length-2)+" đợt khác":"");
 };
 const lines=[];
 const fogPredicted=rs.some(r=>/Sương mù|Sương mờ/.test(r.wx||""));
 function note(hours,text){
  const linked=hours.filter((r,i)=>i&&diff(r.stamp,hours[i-1].stamp)===1||i+1<hours.length&&diff(hours[i+1].stamp,r.stamp)===1);
  if(linked.length)lines.push(interval(linked)+" · "+text);
 }
 if(terrain==="valley_basin")note(timed(o=>o.pool),"Gió yếu và không khí gần bão hòa về đêm hoặc sáng sớm. Khí lạnh có thể tích tụ ở chỗ trũng."+(fogPredicted?" Điều kiện này có thể góp phần làm giảm tầm nhìn.":" Chưa đủ để kết luận có sương mù."));
 if(terrain==="delta")note(timed(o=>o.pool),"Trên địa hình thấp và tương đối bằng phẳng, gió yếu về đêm có thể giữ lớp ẩm sát đất, thuận lợi cho sương mờ.");
 if(terrain==="coastal")note(timed(o=>o.humidEast),(site.code==="VVPT"?"Gió từ Đông Nam đến Nam":"Gió từ cung Đông")+" đi kèm độ ẩm cao và mây thấp hoặc mưa. Có khả năng bổ sung ẩm từ biển."+
  (["B","C"].includes(zone)?" Nếu dòng khí gặp sườn đón gió, mây và mưa có thể tăng ở khu vực đó.":""));
 if(terrain==="highland")note(timed(o=>o.plateau),"Không khí gần bão hòa và mây thấp hoặc sương. Nơi địa hình cao có thể nằm trong lớp mây, làm giảm tầm nhìn.");
 note(timed(o=>o.hotWest),"Gió từ phía Tây đi kèm nóng khô. Có thể có hiệu ứng khuất gió sau núi, chưa đủ số liệu hai sườn để xác nhận phơn.");
 const focus=seasons.length>1?seasonalFocus.transition:
  ["B","C"].includes(zone)&&seasons[0]==="summer"?"Gió Tây vượt núi có thể gây nóng khô ở phía khuất gió.":seasonalFocus[seasons[0]];
 const label=region+" · "+seasons.map(k=>seasonRules[k][0]).join(" → ");
 return {label,main,other,terrainName,lines,focus,n};
}
function rolePanel(q){
 const c=q.context;
 if(!c)return "";
 const {main,other,terrainName,lines}=c;
 const mainText=main?(main.tentative?"Có thể chịu ảnh hưởng của "+main.title[0].toLowerCase()+main.title.slice(1):main.title):q.spatial.windOnly?"Gió "+q.spatial.windOnly.direction+" ở 850 hPa, chưa rõ hệ thống chi phối":"Chưa đủ bằng chứng về hệ thống chi phối";
 const why=main?[main.common?main.common+" giờ trùng hiện tượng liên quan tại sân bay":"",main.seasonal?"Phù hợp với bối cảnh mùa":"",main.local?main.local+" giờ có điều kiện địa phương hỗ trợ":""].filter(Boolean).join(" · "):"";
 return '<div class="roles"><b>'+c.label+'</b><span>'+c.focus+'</span><div><strong>'+(main?.layer?"Cơ chế chính":"Hình thế chính")+'</strong> · '+mainText+'</div>'+
  (why?'<small>'+why+'</small>':'')+
  (other.length?'<div><strong>Phụ</strong> · '+[...new Set(other.map(m=>m.title+" ("+m.hits.length+"/"+c.n+" giờ)"))].join(" · ")+'</div>':"")+
  (terrainName?'<div><strong>'+terrainName+'</strong> · '+(lines.join(" ")||"Chưa đủ dấu hiệu tại sân bay để tách riêng ảnh hưởng địa hình.")+'</div>':"")+'</div>';
}

function identify(rs,q){
 q.context=localContext(rs,q.spatial);
 const {matches,n,windOnly}=q.spatial,primary=matches[0];
 const parts=[];
 if(q.count<Math.ceil(n/2))return {...q,title:"Chưa đủ dữ liệu khu vực",text:"Chỉ có "+q.count+"/"+n+" giờ có khí áp. Chưa thể nhận định cho toàn khoảng."};
 let title;
 if(primary?.supportOnly&&!windOnly){
  const surface=surfaceSummary(q);
  title=surface.title;
  parts.push("<strong>Mặt đất</strong> · "+surface.text+"<br><strong>Trên cao</strong> · "+primary.title+". "+primary.reason);
 }else if(primary?.id==="flow"){
  title=primary.title;
  const windAt=(level,flow,rh)=>level+" hPa · Gió trung bình "+flow.text+(ok(rh)?", độ ẩm "+numVN(rh,0)+"%":"");
  parts.push(windAt(850,q.f,q.rh)+". "+windAt(700,q.f7,q.mid)+".",primary.limit);
  parts.push("<br><strong>Mặt đất</strong> · "+surfaceSummary(q).text);
 }else if(primary&&!primary.supportOnly){
  title=(primary.tentative?"Có thể chịu ảnh hưởng của ":"Dấu hiệu ")+primary.title[0].toLowerCase()+primary.title.slice(1);
  if(!primary.tentative)parts.push(primary.reason);
  if(primary.value)parts.push(primary.value);
  if(primary.layer)parts.unshift("<strong>Mặt đất</strong> · "+surfaceSummary(q).text+"<br><strong>"+primary.title+"</strong> · ");
 }else if(windOnly){
  title="Gió "+windOnly.direction+" chiếm ưu thế ở 850 hPa";
  parts.push("Gió "+windOnly.direction+" ở 850 hPa trong "+windOnly.hits.length+"/"+n+" giờ. Hai tầng 850 và 700 hPa cùng ghi nhận hướng này trong "+windOnly.both+" giờ đạt yêu cầu về độ đồng nhất.");
  parts.push("Ở 850 hPa, tốc độ trung bình "+(q.f.dir?numVN(wind(q.speed850*3.6))+" "+wu():"chưa rõ")+(ok(q.rh)?", độ ẩm "+numVN(q.rh,0)+"%":"")+".");
  parts.push("<br><strong>Mặt đất</strong> · "+surfaceSummary(q).text);
 }else{
  const surface=surfaceSummary(q);
  title=surface.title+(q.f.dir?" · Gió "+q.f.dir+" ở 850 hPa":"");
  parts.push(surface.text);
 }
 if(primary&&q.ns>=1&&["possibleNorth","high","cold","fade","moist"].includes(primary.id)){
  parts.push("Chênh áp Bắc–Nam trung bình trong ô là "+numVN(q.ns)+" hPa"+(ok(q.wideGap)?", giữa 26°B và 16°B là "+numVN(q.wideGap)+" hPa":"")+".");
  if(primary.tentative)parts.push("Gió 850 hPa yếu hoặc thiếu dữ liệu nên nhận định chỉ dựa vào trường áp.");
  if(q.spatial.modified)parts.push("Có khả năng khối khí biến tính. Trong "+q.spatial.modified+"/"+n+" giờ, gió 850 hPa chuyển từ Bắc hoặc Đông Bắc sang Đông hoặc Đông Nam, nhiệt độ và độ ẩm tăng so với cùng giờ hôm trước. Chưa xác nhận nguồn gốc khối khí.");
  else if(primary.tentative||(primary.id==="fade"&&!primary.coldHistory))parts.push("Chưa xác định được đây có phải áp cao lạnh lục địa hay không.");
 }
 if(!primary){
  if(q.f.dir==="Tây Nam"&&q.rh>=80)parts.push("Gió Tây Nam ẩm ở 850 hPa chưa đủ để nhận diện gió mùa. Cần đối chiếu thêm gió mặt đất và hoàn lưu trên diện rộng.");
  if(!windOnly&&q.f.dir==="Đông"&&q.f7.dir==="Đông")parts.push("Gió trung bình ở 850 và 700 hPa đều là gió Đông, nhưng chưa đủ số giờ cùng hướng để xác nhận đới gió Đông duy trì.");
 }
 if(primary?.layer&&!primary.supportOnly&&q.f.dir&&!windOnly)parts.push("<br>");
 if(!q.f.dir&&!primary?.tentative&&!windOnly)parts.push("Gió 850 hPa thiếu dữ liệu hoặc không đồng nhất trong ô lưới.");
 if(!q.f.dir&&q.f7.dir)parts.push("Ở 700 hPa, gió "+q.f7.text+".");
 if(q.f.dir&&primary?.id!=="flow"&&!windOnly)parts.push("Ở 850 hPa, gió "+q.f.text+(ok(q.rh)?", độ ẩm trung bình "+numVN(q.rh,0)+"%":"")+".");
 if(ok(q.dp)){
  const trend="So với cùng giờ hôm trước, khí áp khu vực "+(Math.abs(q.dp)<.05?"gần như không đổi":(q.dp>0?"tăng ":"giảm ")+numVN(Math.abs(q.dp))+" hPa")+".";
  if(primary?.layer&&!primary.supportOnly)parts[0]=parts[0].replace("<br>"," "+trend+"<br>");
  else parts.push(trend);
 }
 // Keep the surface interpretation distinct from winds aloft and station weather.
 const background=q.spatial.flank&&(!primary||primary.supportOnly||primary.id==="flow");
 if(background){
  title="Mặt đất có dấu hiệu rìa nam vùng áp cao phía Bắc";
  parts.unshift("Trong "+q.spatial.flank+"/"+n+" giờ, khí áp giảm từ 26°B qua 21°B xuống 16°B trên hai kinh tuyến kề nhau gần sân bay. Đây là suy luận từ trường áp, chưa định vị được tâm áp.");
 }else if(primary?.supportOnly&&!windOnly&&compass.includes(q.f.dir)){
  title+=" · Gió trung bình "+q.f.dir+" ở 850 hPa";
 }
 return {...q,background:!!background,title,text:parts.join(" ")};
}
function spatialEvidence(q){
 const rows=[];
 const line=(label,now,then,unit)=>{
  if(!ok(now))return;
  const signed=n=>(n>0?"+":"")+numVN(n);
  rows.push('<div class="synrow"><b>'+label+'</b><span>'+signed(now)+' '+unit+(ok(then)?' · 24 giờ trước '+signed(then)+' '+unit:'')+'</span></div>');
 };
 line("26°B − 16°B",q.wideGap,q.oldGap,"hPa");
 line("Đông − Tây",q.eastBias,q.oldBias,"hPa");
 return rows.length?'<details class="synHelp"><summary>Đối chiếu trường áp phía Bắc</summary>'+rows.join("")+'<p>Trung bình khung giờ đã chọn. Dòng đầu so sánh hai vĩ tuyến. Dòng sau lấy trung bình 111–116°Đ trừ 96–101°Đ tại 26°B. Số dương cho biết phía Bắc hoặc phía Đông có khí áp cao hơn.</p></details>':"";
}
function interpretation(rs,q){
 const parts=[q.text];
 if(q.count<Math.ceil(q.spatial.n/2))return q.text;
 if(ok(q.mid)&&q.rh>=80&&q.mid<60){
  parts.push("Lớp ẩm tập trung ở tầng thấp. Không khí khô hơn ở 700 hPa"+(ok(q.w)&&q.w<-.005?" và chuyển động đi xuống":"")+" ít thuận lợi cho mây phát triển theo chiều thẳng đứng.");
  if(rs.some(r=>r.wx.includes("Mưa phùn")))parts.push("Dự báo tại sân bay có mưa phùn. Cần chú ý các giờ chân mây hạ thấp.");
 }else if(q.together>=2){
  parts.push("Gió hội tụ, không khí ẩm và đi lên cùng xuất hiện ở 700 hPa trong "+q.together+" giờ, thuận lợi cho mây phát triển. Chỉ riêng các dấu hiệu này chưa đủ kết luận có dông.");
 }else if(q.rh>=80)parts.push("Độ ẩm ở 850 hPa cao. Khả năng xuất hiện sương còn phụ thuộc độ ẩm sát đất và gió tại sân bay.");
 if((q.spatial.aloftLow||q.spatial.aloftHigh)&&!["low","ridge"].includes(q.spatial.matches[0]?.id)){
  const low=q.spatial.aloftLow;
  parts.push("Ở 500 hPa có dấu hiệu "+(low?"rãnh thấp":"sống cao")+" trong "+(low||q.spatial.aloftHigh)+"/"+q.spatial.n+" giờ. Độ cao địa thế vị trên kinh tuyến gần sân bay "+(low?"thấp":"cao")+" hơn cả hai phía Đông và Tây ít nhất 10 m trên hai vĩ tuyến kề nhau.");
 }else if(!q.spatial.aloftLow&&!q.spatial.aloftHigh&&ok(q.dz)&&Math.abs(q.dz)>=10)parts.push("Độ cao mặt 500 hPa "+(q.dz<0?"thấp":"cao")+" hơn trung bình hai phía Đông và Tây. Cần xem thêm bản đồ để xác định "+(q.dz<0?"rãnh":"sống")+" trên cao.");
 return parts.join(" ");
}
function synEvidence(rs,q){
 const change=(v,u)=>ok(v)?(Math.abs(v)<.05?"gần như không đổi":(v>0?"tăng ":"giảm ")+numVN(Math.abs(v))+" "+u)+" so với cùng giờ hôm trước":"";
 const gradient=(v,a,b)=>ok(v)?Math.abs(v)<.1?a+" và "+b+" gần ngang nhau":(v>0?a:b)+" cao hơn "+(v>0?b:a)+" "+numVN(Math.abs(v))+" hPa":"";
 const val=(v,u,n=1)=>ok(v)?numVN(v,n)+" "+u:"";
 const line=(name,...arr)=>{const txt=arr.filter(Boolean).join(", ");return '<div class="synrow"><b>'+name+'</b><span>'+(txt?txt+".":"Thiếu số liệu.")+'</span></div>'};
 const air=ok(q.w)?(Math.abs(q.w)<.005?"Chuyển động đứng yếu":(q.w>0?"Đi lên ":"Đi xuống ")+val(Math.abs(q.w),"m/s",3)):"";
 const conv=ok(q.conv)?(Math.abs(q.conv)<.05?"hội tụ trung bình gần 0":(q.conv>0?"hội tụ ":"phân kỳ ")+val(Math.abs(q.conv),"× 10⁻⁵ s⁻¹",2)):"";
 const ztext=ok(q.dz)?Math.abs(q.dz)<5?"ít chênh lệch dọc hướng Đông–Tây":(q.dz>0?"cao hơn":"thấp hơn")+" trung bình hai điểm Đông và Tây "+numVN(Math.abs(q.dz),0)+" m":"";
 const winds=f=>f.dir?"gió "+f.text:"";
 return line("Mặt đất",ok(q.p)?"Áp suất quy về mực biển "+val(q.p,"hPa"):"",change(q.dp,"hPa"),gradient(q.ns,"Bắc","Nam"),gradient(q.ew,"Đông","Tây"))+
 line("925 hPa",winds(q.f925),val(q.t925,"°C"),ok(q.rh925)?"RH "+val(q.rh925,"%",0):"",ok(q.at925)?"bình lưu nhiệt "+val(q.at925,"°C/6 giờ"):"",ok(q.adv)?"bình lưu RH "+val(q.adv,"điểm %/6 giờ"):"")+
 line("850 hPa",winds(q.f),val(q.t,"°C"),change(q.dt,"°C"),ok(q.rh)?"RH "+val(q.rh,"%",0):"")+
 line("700 hPa",winds(q.f7),ok(q.mid)?"RH "+val(q.mid,"%",0):"",air,conv,q.together?q.together+" giờ đồng thời ẩm, hội tụ và có dòng lên":"")+
 line("500 hPa",winds(q.f5),ok(q.z)?"độ cao địa thế vị "+val(q.z,"m",0):"",ztext)+
 line("200 hPa",winds(q.f200),ok(q.div)?"phân kỳ ngang "+val(q.div,"× 10⁻⁵ s⁻¹",2):"");
}
function timeBlocks(rs){
 const blocks=[];
 for(const r of rs){
  const prev=blocks.at(-1)?.at(-1);
  if(!prev||Math.floor(+stamp(prev.stamp).slice(0,2)/6)!==Math.floor(+stamp(r.stamp).slice(0,2)/6)||diff(r.stamp,prev.stamp)!==1)blocks.push([]);
  blocks.at(-1).push(r);
 }
 return blocks;
}
function dayCoverage(d,rs){
 const times=new Set(rs.map(r=>r.stamp));
 const incomplete=rs.filter(r=>r.mos_values?.quality_control?.missing?.length).length;
 const missing=Array.from({length:24},(_,i)=>String(i).padStart(2,"0"))
  .filter(h=>!times.has(d+"T"+h+":00"));
 return date(d)+" · 00h–23h"+(missing.length?" · Thiếu "+missing.join("h, ")+"h":" · Đủ 24 mốc giờ")+(incomplete?" · "+incomplete+" giờ thiếu biến":"");
}
function synImpact(rs){
 const groups=[];
 for(const r of rs){
  const prior=groups.at(-1);
  if(prior&&prior.wx===r.wx&&diff(r.stamp,prior.hours.at(-1).stamp)===1)prior.hours.push(r);
  else groups.push({wx:r.wx,hours:[r]});
 }
 return groups.map(g=>synRange(g.hours)+" "+esc(g.wx)).join(" · ");
}
// Compare equally spaced valid times in the same model run.
function fieldTrend(rs,signal){
 const reg=data.regional||{};
 const hits=rs.filter(r=>signal?.hits?.includes(r.stamp));
 const target=hits.length?hits:rs;
 const t=target[Math.floor((target.length-1)/2)].stamp;
 const times=[-6,0,6].map(h=>new Date(Date.parse(t+"Z")+h*3600000).toISOString().slice(0,16));
 const ps=times.map(k=>reg[k]);
 if(!ps[1]||(!ps[0]&&!ps[2]))return "";
 const id=signal?.id;
 const key={vortex:"cycloneAt",anti:"anticycloneAt",troughEW:"troughEWAxis",monsoonTrough:"troughEWAxis",troughNS:"troughNSAxis"}[id];
 const lat=key==="troughEWAxis",point=key?.endsWith("At");
 const pos=ps.map(p=>{
  const v=p?.[key];
  if(!key||!ok(p?.p))return null;
  const magnitude=p[key.replace(/(Axis|At)$/,"")];
  if(!ok(magnitude)||magnitude<=0)return null;
  if(point)return Array.isArray(v)&&v.length===2&&v.every(ok)?v:null;
  return ok(v)?(lat?[v,0]:[0,v]):null;
 });
 const loc=v=>point?v[0]+"°B "+v[1]+"°Đ":lat?v[0]+"°B":v[1]+"°Đ";
 let trend="",values=[],unit="",label="";
 if(pos.every(Boolean)){
  const [[y0,x0],[y1,x1],[y2,x2]]=pos;
  const dy=y2-y0,dx=x2-x0;
  const consistent=(y1-y0)*(y2-y1)>=0&&(x1-x0)*(x2-x1)>=0;
  label=point?"Vị trí xoáy trên lưới":"Trục rãnh trên lưới";
  values=pos.map(loc);
  trend=!consistent?"Vị trí dao động, chưa rõ hướng":!dx&&!dy?"Chưa thấy đổi ô lưới":
   "Vị trí tín hiệu lệch về "+compass[(Math.round(Math.atan2(dx,dy)*4/Math.PI)+8)%8];
  const site=data.sites[data.code];
  if(consistent&&(dx||dy)&&ok(site.lat)&&ok(site.lon)){
   const dist=([y,x])=>Math.hypot(point||lat?y-site.lat:0,point||!lat?(x-site.lon)*Math.cos(site.lat*Math.PI/180):0);
   const [a,b,c]=pos.map(dist);
   if(a>=b&&b>=c&&a-c>1)trend+=" · gần sân bay hơn";
   if(a<=b&&b<=c&&c-a>1)trend+=" · xa sân bay hơn";
  }
 }else{
  const opts={
   cold:["t850","Nhiệt 850 hPa","°C",1],shift:["t850","Nhiệt 850 hPa","°C",1],
   high:["ns","Chênh áp Bắc–Nam","hPa",.5],possibleNorth:["ns","Chênh áp Bắc–Nam","hPa",.5],
   fade:["northGap","Chênh áp 26°B–16°B","hPa",.5],eastPressure:["eastBias","Chênh áp Đông–Tây","hPa",.5],
   low:["z500","Độ cao 500 hPa","m",10],ridge:["z500","Độ cao 500 hPa","m",10],
   lift:["w700","Dòng thẳng đứng 700 hPa","m/s",.02],subsidence:["w700","Dòng thẳng đứng 700 hPa","m/s",.02],
   jet:["s200","Gió 200 hPa","m/s",2],se:["s925","Gió 925 hPa","m/s",1],
   moist:["rh850","Độ ẩm 850 hPa","%",5],conv850:["rh850","Độ ẩm 850 hPa","%",5]
  };
  const flow=["swWide","sw","neWide","eastWide","east","dryWest","flow"].includes(id);
  const fallback=["p","Khí áp khu vực","hPa",.5];
  let spec=opts[id]||(flow?["s850","Gió 850 hPa","m/s",1]:fallback);
  const usable=k=>ok(ps[1]?.[k])&&(ok(ps[0]?.[k])||ok(ps[2]?.[k]));
  if(!usable(spec[0]))spec=fallback;
  const [k,l,u,limit]=spec;
  if(!usable(k))return "";
  label=l;unit=u;
  const a=ps.map(p=>p?.[k]);
  values=a.map(v=>numVN(v,k==="w700"?2:1));
  const delta=(x,y)=>Math.abs(y-x)<limit?0:Math.sign(y-x);
  const m=ok(a[0])?delta(a[0],a[1]):null,n=ok(a[2])?delta(a[1],a[2]):null;
  const word=d=>d>0?"tăng":d<0?"giảm":"ít đổi";
  trend=m===null?"6 giờ tới "+word(n):n===null?"6 giờ trước "+word(m):
   m===n?(m?"Duy trì xu hướng "+word(m):"Ít thay đổi"):"Trước "+word(m)+", tới "+word(n);
  if(key)trend+=" · Chưa đủ vị trí để xác định dịch chuyển";
 }
 const seq=times.map((k,i)=>synTime({stamp:k})+" "+date(k)+"  "+values[i]).join(" → ");
 return '<div class="evolution"><b>'+esc(label)+'</b> · '+esc(trend)+'<small>IFS · '+esc(seq+(unit?" "+unit:""))+'</small></div>';
}

function layerBrief(rs){
 const q=synStats(rs), c=q.context, matches=q.spatial.matches;
 const find=ids=>matches.find(m=>ids.split(" ").includes(m.id));
 const surface=find("cold high fade eastPressure possibleNorth moist heat troughEW troughNS monsoonTrough vortex anti");
 const near=find("inversion se"), low=find("conv850 swWide sw neWide eastWide shift dryWest band east flow");
 const mid=find("lift subsidence"), high=find("low ridge high500 easternRidge"), top=find("div jet");
 const title=m=>m?(m.tentative||m.provisional?"Có thể có · ":"")+m.title:"";
 const air=(f,rh)=>[f?.dir?"Gió "+f.text:"",ok(rh)?"RH "+fmt(rh)+"%":""].filter(Boolean).join(" · ");
 const row=(label,m,detail)=>'<div><dt>'+label+'</dt><dd>'+esc([title(m),detail].filter(Boolean).join(" · ")||"Thiếu dữ liệu")+'</dd></div>';
 const ground=title(surface)||surfaceSummary(q).title;
 const a=(c?.main!==mid&&c?.main)||surface||low||near,b=mid||high||top;
 const common=a&&b?a.hits.filter(t=>b.hits.includes(t)):[];
 const together=a!==b&&common.some((t,i)=>i&&diff(t,common[i-1])===1);
 const joint=rs.filter(r=>{
  const p=data.regional?.[r.stamp];
  return p&&p.rh850>=80&&lifting(p);
 });
 const moist=joint.some((r,i)=>i&&diff(r.stamp,joint[i-1].stamp)===1);
 const site=rs.filter(r=>r.rh>=94&&ok(r.spread)&&r.spread>=0&&r.spread<=1&&r.low>=70);
 let effect=moist?"Lớp ẩm 850 hPa trùng với hội tụ và dòng lên 700 hPa, thuận lợi cho mây phát triển và mưa.":
 site.some((r,i)=>i&&diff(r.stamp,site[i-1].stamp)===1)?"Không khí sát đất gần bão hòa, mây thấp nhiều. Tầm nhìn có thể giảm.":
 mid?.id==="subsidence"?"Tầng giữa khô, dòng giáng có thể hạn chế mây đối lưu.":
 "Chưa đủ dấu hiệu để quy thời tiết tại sân bay cho một hệ thống cụ thể.";
 const groundEffect=c?.lines?.[0]?.split(" · ").at(-1);
 const terrain=c?.terrainName?'<p><b>'+esc(c.terrainName)+'</b> · '+esc(groundEffect||"Chưa thấy tác động địa hình rõ trong khung giờ này.")+'</p>':"";
 const heading=together?title(a)+" kết hợp "+title(b).replace(/^[A-ZĐÀ-Ỹ](?=\p{Ll})/u,x=>x.toLocaleLowerCase("vi")):
 title(a)||title(b)||ground;
 return '<small>'+esc(c?.label||"")+'</small><h3>'+esc(heading)+'</h3>'+
 fieldTrend(rs,a||b)+'<p class="combination">'+esc(effect)+'</p>'+terrain+
 '<b>'+esc(data.sites[data.code].name)+'</b> · '+synImpact(rs)+
 '<details class="synHelp"><summary>Mặt đất và các tầng khí quyển</summary><dl class="layers">'+
 row("Mặt đất",surface,surface?(ok(q.p)?numVN(q.p)+" hPa":""):ground)+
 row("925 hPa",near,air(q.f925,q.rh925))+
 row("850 hPa",low,air(q.f,q.rh))+
 row("700 hPa",mid,air(q.f7,q.mid))+
 row("500 hPa",high,air(q.f5))+
 row("200 hPa",top,air(q.f200))+'</dl></details>'+
 '<details class="synHelp"><summary>Căn cứ nhận định</summary><p>'+esc(ground)+
 '. Các mốc IFS là trường mô hình cùng phiên, cách nhau 6 giờ. Thay đổi vị trí trên lưới thưa chưa xác nhận đường đi của tâm áp hay front. Các hình thế cần duy trì hơn nửa khung, có ít nhất hai giờ liền nhau. Chỉ ghép khi cùng xuất hiện ít nhất hai giờ liên tiếp. Gió mạnh trên cao riêng lẻ chưa đủ để kết luận có mưa.</p>'+supportPanel(q)+'</details>';
}
function qc2Daily(rs){
 const days=new Map();
 for(const r of rs){const k=r.stamp.slice(0,10);if(!days.has(k))days.set(k,[]);days.get(k).push(r)}
 const rows=[];
 for(const [d,list] of days){
  const dataRows=list.filter(r=>r.mos_values?.aviation_v2);
  if(!dataRows.length)continue;
  const collect=test=>dataRows.filter(r=>test(r.mos_values.aviation_v2)).map(r=>stamp(r.stamp));
  const fog=collect(q=>["radiation","advection","drizzle_stratus","highland_cloud"].includes(q.fog_signal));
  const ceiling=collect(q=>q.ceiling?.state==="low_deck_estimate"&&ok(q.ceiling.estimated_ft)&&q.ceiling.estimated_ft<=1000);
  const storm=collect(q=>["model_thunder","ingredients"].includes(q.precipitation?.convection));
  const uncertain=collect(q=>ok(q.ensemble?.visibility_range_m?.[0])&&q.ensemble.visibility_range_m[1]-q.ensemble.visibility_range_m[0]>=5000);
  const desc=(label,arr)=>label+": "+(arr.length?arr.join(", "):"chưa có tín hiệu")+"";
  rows.push("<p><b>"+date(d)+"</b> · "+dataRows.length+"/"+list.length+" mốc có chẩn đoán<br>"+[desc("Cơ chế sương/mây thấp",fog),desc("Ứng viên trần ≤1.000 ft",ceiling),desc("Tín hiệu đối lưu",storm),desc("Tầm nhìn bất đồng ≥5 km",uncertain)].map(esc).join("<br>")+"</p>");
 }
 return rows.length?'<details class="synHelp"><summary>QC2 · Tín hiệu theo ngày (thử nghiệm)</summary>'+rows.join("")+'<small>Không phải bản tin TAF hay mức độ tin cậy đã hiệu chuẩn. Chưa có tín hiệu không đồng nghĩa hiện tượng sẽ không xảy ra.</small></details>':"";
}
function renderSynoptic(){
 const box=$("outlook"),prev=$("slot")?.value;
 const forecast=day?view:view.filter(r=>r.stamp>=current);
 const blocks=timeBlocks(view);
 $("period").hidden=true;
 if(!blocks.length){box.textContent="Không có giờ dự báo trong kỳ.";return}
 box.innerHTML=(forecast.length?periodBulletin(forecast,range,!!day):"<p>Chưa có dữ liệu cho thời hạn đã chọn.</p>")+
  qc2Daily(forecast)+'<details class="synHelp" id="sixHour"><summary>Chi tiết từng tầng theo khung giờ</summary><select aria-label="Khung giờ hình thế"  id="slot"></select><article id="layerBody"></article></details>';
 const slot=$("slot");
 for(const block of blocks)slot.add(new Option(date(block[0].stamp)+" · "+synRange(block),block[0].stamp));
 slot.value=blocks.find(b=>b[0].stamp===prev)?.[0].stamp||
  blocks.find(b=>b.some(r=>r.stamp===current))?.[0].stamp||blocks[0][0].stamp;
 slot.onchange=()=>{
  const rs=blocks[slot.selectedIndex];
  $("layerBody").innerHTML=(!data.regional?'<p>'+esc(data.regionalError||"Thiếu lưới khu vực")+'</p>':"")+layerBrief(rs);
  const target=frameStart(slot.value);
  $("regionalPanel").hidden=!data.circulation?.[target];
  if(!$("regionalPanel").hidden&&Array.from($("frame").options).some(o=>o.value===target)){
   $("frame").value=target;$("frame").onchange?.();
  }
 };
 slot.onchange();
}
function supportPanel(q){
 const {matches,n,paired}=q.spatial;
 const a=q.spatial.windOnly||matches[0];
 const gradeFor=m=>!m?"Chưa xác định":m.tentative||m.provisional||m.hits.length*4<n*3||q.count<n||n<4?"Hạn chế":"Vừa";
 const grade=q.background?"Hạn chế":gradeFor(a);
 const label=q.background?q.spatial.flank+"/"+n+" giờ có dấu hiệu từ trường áp":q.spatial.windOnly?"Đánh giá riêng gió 850 hPa":!a?"Chưa có tín hiệu đạt ngưỡng duy trì":a.hits.length+" / "+n+(a.supportOnly?" giờ có tín hiệu phụ":" giờ đạt tiêu chí chính");
 const extra=matches.slice(1).filter((m,i)=>matches.findIndex(x=>x.title===m.title)===i+1);
 const overlap=m=>m.hits.filter(t=>a.hits.includes(t)).length;
 const row=m=>'<li><b>'+m.title+'</b> · '+m.hits.length+'/'+n+' giờ · '+gradeFor(m)+(m!==a?' · '+overlap(m)+' giờ trùng tín hiệu đầu tiên':'')+'<br>'+m.reason+(m.value?' '+m.value:'')+'<br><small>'+timeBlocks(m.hits.map(stamp=>({stamp}))).map(block=>synRange(block)+" "+date(block[0].stamp)).join(", ")+'</small></li>';
 return '<div class="support"><div><b>'+(q.background?'Độ tin cậy nhận định mặt đất':a?.supportOnly?'Độ tin cậy tín hiệu phụ':a?.id==='flow'||q.spatial.windOnly?'Độ tin cậy về hướng gió':'Độ tin cậy nhận dạng')+' · '+grade+'</b> <small style="display:inline">(ước tính định tính)</small></div>'+(!q.context&&extra.length?'<div><b>Cùng ghi nhận trong kỳ</b> · '+extra.slice(0,2).map(m=>m.title).join(" · ")+(extra.length>2?" · và "+(extra.length-2)+" tín hiệu khác":"")+'</div>':"")+
 '<small>'+label+' · '+q.count+'/'+n+' giờ có khí áp · '+paired+'/'+n+' giờ đối chiếu được với hôm trước</small>'+
 (matches.length?'<details><summary>Vì sao có nhận định này?</summary><ol>'+matches.map(row).join("")+'</ol><small>Chỉ xếp các tín hiệu đã đạt tiêu chí. Ưu tiên dấu hiệu rõ, số giờ trùng với hiện tượng tại sân bay, điều kiện địa hình rồi thời gian duy trì. Mùa theo tháng chỉ phân thứ tự khi các tiêu chí trên ngang nhau. Trùng thời gian không chứng minh nguyên nhân. Tín hiệu 500–200 hPa được trình bày riêng để bổ sung cho dự báo tại sân bay. Mức vừa cần ít nhất 4 mốc và đủ giờ khí áp trong bảng và ít nhất 75% số mốc đạt tiêu chí. Thiếu mốc, tín hiệu ngắn hơn hoặc chỉ có trường áp để suy đoán rìa áp cao thì mức hạn chế. Đây là quy ước thử nghiệm, không phải xác suất đúng.</small></details>':"")+'</div>';
}
function briefReason(q){
 const {n,windOnly}=q.spatial,m=q.context?.main;
 if(q.count<Math.ceil(n/2))return "Có khí áp trong "+q.count+"/"+n+" giờ. Chỉ xem được dự báo tại sân bay.";
 if(q.background){
  const south=["Nam","Tây Nam"].includes(q.f.dir);
  const wind=q.f.dir?"Ở 850 hPa, gió trung bình "+q.f.text+". ":"";
  return q.spatial.flank+"/"+n+" giờ có khí áp giảm dần từ Bắc xuống Nam trên hai kinh tuyến. "+wind+(south?"Chưa đủ căn cứ xác nhận không khí lạnh tăng cường.":"Chưa đủ căn cứ xác định nguồn gốc khối khí.");
 }
 if(m){
  const reason=m.short||{
   high:"Áp phía Bắc cao hơn phía Nam, gió Bắc hoặc Đông Bắc ở 850 hPa.",
   cold:"Áp tăng, nhiệt độ 850 hPa giảm, gió Bắc hoặc Đông Bắc.",
   possibleNorth:"Phía Bắc cao hơn phía Nam ít nhất 2 hPa nhưng gió 850 hPa yếu hoặc thiếu.",
   fade:"Áp phía Bắc và chênh áp Bắc–Nam cùng giảm.",
   inversion:"Không khí ở 925 hPa ấm hơn sát đất và có độ ẩm cao.",
   flow:"Gió cùng hướng ở hai tầng. Chưa xác định được hệ thống chi phối."
  }[m.id]||(m.value||m.reason).split(". ")[0].replace(/\.?$/,".");
  return m.hits.length+"/"+n+" giờ đạt tiêu chí. "+reason;
 }
 const gap=ok(q.ns)&&Math.abs(q.ns)>=1&&(!ok(q.ew)||Math.abs(q.ns)>=Math.abs(q.ew))?"Áp phía "+(q.ns>0?"Bắc cao hơn phía Nam ":"Nam cao hơn phía Bắc ")+numVN(Math.abs(q.ns))+" hPa. ":"";
 if(windOnly)return windOnly.hits.length+"/"+n+" giờ cùng hướng. "+gap+"Chưa rõ hệ thống chi phối.";
 if(gap&&q.ns>=1&&["Nam","Tây Nam"].includes(q.f.dir))return gap+"Gió "+q.f.dir+" ở 850 hPa chưa ủng hộ nhận định không khí lạnh tràn xuống.";
 return (gap||(q.f.dir?"Gió trung bình ở 850 hPa "+q.f.text+". ":""))+"Chưa thấy hệ thống chi phối đủ lâu trong kỳ.";
}



