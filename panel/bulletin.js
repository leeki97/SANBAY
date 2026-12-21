"use strict";
function periodBulletin(rs, horizon, singleDay){
 const site=data.sites[data.code];
 const at=r=>synTime(r)+" "+date(r.stamp);
 const span=a=>at(a[0])+" – "+at(a.at(-1));
 const extreme=(a,k,sign=1)=>a.reduce((best,r)=>ok(r[k])&&(!best||sign*r[k]<sign*best[k])?r:best,null);
 const name=m=>(m.tentative||m.provisional?"Có thể có ":"")+m.title;
 function regime(a){
  const q=synStats(a), main=q.context?.main;
  const label=main?name(main):q.title;
  const upper=q.spatial.matches.find(m=>upperOnly.has(m.id)&&m!==main&&main&&
   m.hits.some((t,i)=>i&&diff(t,m.hits[i-1])===1&&main.hits.includes(t)&&main.hits.includes(m.hits[i-1])));
  return {q,label,upper};
 }
 const groups=[];
 for(const r of rs){
  const last=groups.at(-1),prev=last?.at(-1);
  if(!prev||prev.stamp.slice(0,10)!==r.stamp.slice(0,10)||diff(r.stamp,prev.stamp)!==1)groups.push([]);
  groups.at(-1).push(r);
 }
 const short=singleDay||horizon<=48;
 const periods=short?timeBlocks(rs):groups;
 let previous;
 const phases=periods.map((a,i)=>{
  const {q,label,upper}=regime(a);
  const id=q.context?.main?.id;
  const changed=id&&previous&&id!==previous&&diff(a[0].stamp,periods[i-1].at(-1).stamp)===1;
  previous=id;
  const p=ok(q.p)?numVN(q.p)+" hPa":"";
  const change=ok(q.dp)?(q.dp>0?"+":"")+numVN(q.dp)+" hPa so với cùng giờ hôm trước":"";
  const worst=extreme(a,"v");
  const weather=[...new Set(a.map(r=>r.wx).filter(Boolean))];
  const notable=weather.filter(x=>/mưa|dông|sương|mù/i.test(x));
  const wx=(notable.length?notable:weather).slice(0,3).join(", ");
  const interval=date(a[0].stamp)+(a.length===24?"":" · "+synRange(a));
  return '<li><b>'+esc(interval)+(changed?'<br><small>Đổi hình thế</small>':'')+'</b><div><strong>'+esc(label)+'</strong>'+
    (upper?" · "+esc(name(upper)):"")+'<br>'+esc([wx,worst&&worst.v<5000?"Tầm nhìn "+vis(worst)+" lúc "+synTime(worst):"",p,change].filter(Boolean).join(" · "))+'</div></li>';
 });
 const first=rs.slice(0,6).filter((r,i)=>diff(r.stamp,rs[0].stamp)===i);
 const {q,label,upper}=regime(first),ctx=q.context;
 const terrain=groups.map(a=>synStats(a).context?.lines?.[0]).find(Boolean);
 const layer=(title,text)=>text?'<div><b>'+title+'</b> · '+esc(text)+'</div>':"";
 const main=q.context?.main;
 const level=(f,h)=>f.dir?h+" hPa "+f.text:"";
 const air=[level(q.f,"850"),level(q.f7,"700")].filter(Boolean).join(", ");
 const aloft=[level(q.f5,"500"),level(q.f200,"200")].filter(Boolean).join(", ");
 const lowPressure=q.spatial.matches.find(m=>"cold high fade eastPressure possibleNorth moist heat troughEW troughNS monsoonTrough vortex anti".split(" ").includes(m.id));
 const key=lowPressure?name(lowPressure):surfaceSummary(q).title;
 const v=extreme(rs,"v"),b=extreme(rs,"b"),rain=extreme(rs,"p",-1),storm=extreme(rs,"ts",-1);
 const wet=rs.filter(r=>ok(r.a)),total=wet.reduce((s,r)=>s+r.a,0);
 const events=rs.filter(r=>/mưa|dông/i.test(r.wx));
 const rainy=extreme(events,"a",-1)||events[0];
 const winds=rs.filter(r=>ok(r.wind_direction_10m)&&ok(r.w)&&r.w>0);
 const direction=r=>compass[(Math.round(r.wind_direction_10m/45)+8)%8];
 const turns=winds.find((r,i)=>i>=2&&i+1<winds.length&&diff(winds[i+1].stamp,winds[i-2].stamp)===3&&
  direction(r)===direction(winds[i+1])&&direction(winds[i-1])===direction(winds[i-2])&&
  Math.cos((r.wind_direction_10m-winds[i-1].wind_direction_10m)*Math.PI/180)<.01);
 const peak=extreme(rs,"w",-1);
 const desc=[
 layer("Mưa và dông",[rainy?rainy.wx+" lúc "+at(rainy):"",wet.length?numVN(total)+" mm"+(wet.length<rs.length?" trong "+wet.length+" giờ có số liệu":""):"",
 rain?"Xác suất mưa cao nhất "+fmt(rain.p)+"%"+(rain.p?" lúc "+at(rain):""):"",storm?"Dông cao nhất "+fmt(storm.ts)+"%"+(storm.ts?" lúc "+at(storm):""):""].filter(Boolean).join(" · ")),
 layer("Tầm nhìn",v?(v.cap?"≥10 km trong các giờ có số liệu":"Thấp nhất "+vis(v)+" lúc "+at(v)+(v.wx?" · "+v.wx:"")):"Thiếu dữ liệu"),
 layer("Mây ước tính",b?"Chân mây thấp nhất "+fmt(b.b)+" "+cu()+" lúc "+at(b)+(ok(b.top)&&b.top>=b.b?" · Đỉnh mây cùng giờ "+fmt(b.top)+" "+cu():" · Thiếu đỉnh mây cùng giờ"):"Thiếu chân mây"),
 layer("Gió 10 m",peak?(winds.length?"Đầu kỳ "+(rs[0].w===0?"lặng gió":winds[0]===rs[0]?direction(winds[0]):"chưa rõ hướng")+(turns?", chuyển sang "+direction(turns)+" lúc "+at(turns):"")+" · ":"")+"Mạnh nhất "+spd(peak.w)+" "+wu()+" lúc "+at(peak):"")
 ].join("");
 const expected=singleDay?24:horizon;
 const period=singleDay?date(rs[0].stamp):horizon>=120?horizon/24+" ngày":horizon+" giờ";
 return '<section class="wxReport"><h3>'+esc(site.name+" · "+period)+'</h3><small>'+esc(span(rs)+" · Giờ VN · "+rs.length+"/"+expected+" giờ")+'</small>'+
 '<h4>1. Hình thế chi phối · '+esc(span(first))+'</h4><strong>'+esc(label)+(upper?" kết hợp "+esc(name(upper)):"")+'</strong>'+
 (!label.includes(key)?layer("Mặt đất",key):"")+layer("Tầng thấp và giữa",air)+layer("Trên cao",aloft)+fieldTrend(first,main)+
 layer("Địa hình trong kỳ"+(ctx?.terrainName?" · "+esc(ctx.terrainName):""),terrain||"Chưa thấy ảnh hưởng rõ.")+
 '<h4>2. Diễn biến '+(short?"theo khung 6 giờ":"theo ngày")+'</h4><ul>'+phases.join("")+'</ul>'+
 '<h4>3. Thời tiết tại '+esc(site.name)+'</h4>'+desc+'</section>';
}
