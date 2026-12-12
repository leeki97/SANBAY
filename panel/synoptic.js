"use strict";
const compass=["Bắc","Đông Bắc","Đông","Đông Nam","Nam","Tây Nam","Tây","Tây Bắc"];
const numVN=(x,n=1)=>ok(x)?x.toFixed(n).replace(".",","):"—";
const synTime=r=>stamp(r.stamp).slice(0,2)+"h";
const synRange=rs=>synTime(rs[0])+(rs.length>1?"–"+synTime(rs.at(-1)):"");

function synStats(rs){
 const reg=data.regional||{}, points=rs.map(r=>reg[r.stamp]||{});
 const minimum=Math.ceil(rs.length/2);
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
   if(ok(s)&&ok(d)){speeds.push(s);dirs.push(d*Math.PI/180)}
  }
  if(speeds.length<minimum)return {text:"thiếu gió",dir:""};
  const x=avg(dirs.map(Math.cos)),y=avg(dirs.map(Math.sin)),v=avg(speeds);
  const dir=v<1?"yếu":Math.hypot(x,y)<.65?"đổi hướng":compass[(Math.round(Math.atan2(y,x)*4/Math.PI)+8)%8];
  return {dir,text:dir+" "+numVN(wind(v*3.6))+" "+wu()};
 }
 const p=mean("p"),dp=delta("p"),t=mean("t850"),dt=delta("t850"),f=flow(850),f7=flow(700),f5=flow(500);
 const ns=mean("ns"),ew=mean("ew"),rh=mean("rh850"),mid=mean("rh700"),w=mean("w700"),conv=mean("conv"),z=mean("z500"),dz=mean("zDiff");
 const has=(x,a)=>ok(x)&&x>=a;
 const cold=has(dp,1.5)&&ok(dt)&&dt<=-1.5&&["Bắc","Đông Bắc"].includes(f.dir)&&has(ns,1);

 const together=points.filter(q=>has(q.conv,.5)&&has(q.w700,.03)&&has(q.rh700,70)).length;
 return identify(rs,{dns:delta("ns"),cold,p,dp,t,dt,f,f7,f5,ns,ew,rh,mid,w,conv,z,dz,together,count:points.filter(q=>ok(q.p)).length});
}
function bandNear(f){
 if(!f?.grid||!f.corners?.length)return false;
 const [s,w]=f.corners[0],map=new Map(f.grid.map(([y,x,p])=>[y+","+x,p]));
 return [s,s+5].some(y=>[w-5,w].some(start=>[start,start+5,start+10].every(x=>{
  const row=[y-5,y,y+5].map(lat=>map.get(lat+","+x));
  return row.every(ok)&&Math.min(row[0],row[2])-row[1]>=.5;
 })));
}
function identify(rs,q){
 const frames=rs.map(r=>data.circulation?.[r.stamp]).filter(Boolean);
 const band=frames.length&&frames.filter(bandNear).length>frames.length/2;
 const dir=q.f.dir,humid=q.rh>=80,high=q.ns>=2,ne=["Bắc","Đông Bắc"].includes(dir);
 const lift=q.together>=Math.max(2,Math.ceil(rs.length/2));
 const wetSeason=[5,6,7,8,9,10].includes(+rs[0].stamp.slice(5,7));
 const sw=rs.filter(r=>r.wind_direction_10m>=195&&r.wind_direction_10m<=265&&r.wind_speed_10m>=3.6).length>=Math.max(2,rs.length/2);
 const north=q.ns>=1?"Khí áp phía Bắc ô lưới cao hơn phía Nam "+numVN(q.ns)+" hPa. ":"";
 const windText=dir?"Ở 850 hPa, gió "+q.f.text+(ok(q.rh)?", độ ẩm "+numVN(q.rh,0)+"%":"")+". ":"";
 const pressure=ok(q.dp)?"So với cùng giờ hôm trước, khí áp khu vực "+(Math.abs(q.dp)<.05?"gần như không đổi":(q.dp>0?"tăng ":"giảm ")+numVN(Math.abs(q.dp))+" hPa")+". ":"";
 const describe=(title,why="")=>({...q,title,text:why+windText+pressure});
 const trend=ok(q.dns)&&north?(Math.abs(q.dns)<.05?"Chênh áp Bắc–Nam gần như không đổi so với 24 giờ trước. ":"Chênh áp Bắc–Nam "+(q.dns>0?"tăng ":"giảm ")+numVN(Math.abs(q.dns))+" hPa so với cùng giờ hôm trước. "):"";
 const highTrend=high&&ok(q.dns)&&ok(q.dp)?(q.dns>=.5&&q.dp>=1.5?" có xu hướng mạnh lên":q.dns<=-.5&&q.dp<=-1.5?" có xu hướng suy yếu":Math.abs(q.dns)<.5&&Math.abs(q.dp)<1.5?" tiếp tục duy trì":""):"";
 if(q.count<Math.ceil(rs.length/2))return describe("Chưa đủ dữ liệu khu vực","Chỉ hiển thị dự báo tại sân bay.");
 if(q.cold)return describe("Dấu hiệu áp cao lục địa tăng cường và không khí lạnh tràn xuống",north+"Nhiệt độ ở 850 hPa giảm "+numVN(-q.dt)+" °C so với cùng giờ hôm trước. ");
 if(band)return describe("Dấu hiệu rãnh áp thấp gần khu vực"+(lift?" kèm hội tụ ẩm":""),"Trên ba kinh tuyến liền nhau gần ô sân bay, khí áp thấp hơn cả hai hàng phía Bắc và phía Nam. ");
 if(high&&ne)return describe("Dấu hiệu rìa nam áp cao phía Bắc"+highTrend+(humid?" · Gió "+dir+" ẩm":""),north+trend);
 if(high&&["Đông","Đông Nam"].includes(dir)&&humid&&q.ew>0)return describe("Dấu hiệu rìa tây nam vùng áp cao, gió "+dir+" ẩm",north+"Phía Đông có khí áp cao hơn phía Tây "+numVN(q.ew)+" hPa. ");
 if(lift&&dir==="Đông"&&q.f7.dir==="Đông")return describe("Dấu hiệu nhiễu động trong đới gió Đông","Gió Đông ở cả 850 và 700 hPa đi kèm hội tụ ẩm và dòng lên. ");
 if(wetSeason&&dir==="Tây Nam"&&sw&&humid)return describe("Dấu hiệu gió mùa Tây Nam ẩm","Gió Tây Nam xuất hiện cả tại sân bay và ở 850 hPa trong mùa gió Tây Nam. ");
 if(lift)return describe("Vùng hội tụ ẩm ở 700 hPa");
 if(high&&["Nam","Tây Nam"].includes(dir))return describe("Dấu hiệu rìa nam vùng khí áp cao · Gió "+dir+(humid?" ẩm":"")+" ở 850 hPa",north+trend+"Gió tầng thấp thổi từ phía Nam nên chưa có cơ sở nhận định không khí lạnh tăng cường. ");
 if(ok(q.ns)&&ok(q.ew)&&Math.abs(q.ns)<1&&Math.abs(q.ew)<1)return describe("Trường áp ít chênh lệch"+(dir?" · Gió "+dir+" ở 850 hPa":""),"Chênh áp Bắc–Nam và Đông–Tây trong ô đều dưới 1 hPa. ");
 if(dir){
  const name=["yếu","đổi hướng"].includes(dir)?"Gió tầng thấp "+dir:"Đới gió "+dir+(humid?" ẩm":"")+" ở tầng thấp";
  return describe(name+(q.dp<=-1.5?" · Khí áp giảm":q.dp>=1.5?" · Khí áp tăng":""),north+"Chưa xác định được hệ thống áp chi phối. ");
 }
 return describe(north?"Trường áp cao hơn về phía Bắc":"Chưa xác định được hệ thống chi phối",north+"Thiếu gió 850 hPa để phân tích hướng hoàn lưu. ");
}

function interpretation(rs,q){
 const parts=[q.text];
 if(!q.count)return q.text;
 if(ok(q.mid)&&q.rh>=80&&q.mid<60){
  parts.push("Lớp ẩm tập trung ở tầng thấp. Không khí khô hơn ở 700 hPa"+(ok(q.w)&&q.w<-.005?" và chuyển động đi xuống":"")+" ít thuận lợi cho mây phát triển theo chiều thẳng đứng.");
  if(rs.some(r=>r.wx.includes("Mưa phùn")))parts.push("Dự báo tại sân bay có mưa phùn. Cần chú ý các giờ chân mây hạ thấp.");
 }else if(q.together>=2){
  parts.push("Gió hội tụ, không khí ẩm và đi lên cùng xuất hiện ở 700 hPa trong "+q.together+" giờ, thuận lợi cho mây phát triển. Chỉ riêng các dấu hiệu này chưa đủ kết luận có dông.");
 }else if(q.rh>=80)parts.push("Độ ẩm ở 850 hPa cao. Khả năng xuất hiện sương còn phụ thuộc độ ẩm sát đất và gió tại sân bay.");
 if(ok(q.dz)&&Math.abs(q.dz)>=10)parts.push("Độ cao mặt 500 hPa "+(q.dz<0?"thấp":"cao")+" hơn hai điểm lân cận tính trung bình. Cần xem thêm bản đồ để xác định "+(q.dz<0?"rãnh":"sống")+" trên cao.");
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
 line("850 hPa",winds(q.f),val(q.t,"°C"),change(q.dt,"°C"),ok(q.rh)?"RH "+val(q.rh,"%",0):"")+
 line("700 hPa",winds(q.f7),ok(q.mid)?"RH "+val(q.mid,"%",0):"",air,conv,q.together?q.together+" giờ đồng thời ẩm, hội tụ và có dòng lên":"")+
 line("500 hPa",winds(q.f5),ok(q.z)?"độ cao địa thế vị "+val(q.z,"m",0):"",ztext);
}
function synImpact(rs){
 const v=extreme("v",-1,rs),b=extreme("b",-1,rs),a=extreme("a",1,rs),ts=extreme("ts",1,rs),g=extreme("g",1,rs);
 const parts=[];
 if(v)parts.push(v.cap?"Tầm nhìn từ 10 km":"Tầm nhìn thấp nhất "+vis(v).replace(".",",")+" lúc "+synTime(v));
 const missing=rs.filter(r=>!ok(r.v)).length;
 if(missing)parts.push("thiếu tầm nhìn "+missing+" giờ");
 if(b)parts.push("chân mây ước tính thấp nhất "+fmt(b.b)+" "+cu()+" lúc "+synTime(b));
 if(g)parts.push("giật đến "+spd(g.g)+" "+wu()+" lúc "+synTime(g));
 if(a?.a>0)parts.push("mưa nhiều nhất "+numVN(a.a,a.a<.1?2:1)+" mm trong giờ kết thúc lúc "+synTime(a));
 if(ts?.ts>=.5)parts.push("xác suất dông cao nhất "+fmt(ts.ts)+"% lúc "+synTime(ts));
 return parts.join(", ")+".";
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
function synWindows(rs){
 return timeBlocks(rs).map(slice=>{
  const q=synStats(slice),v=extreme("v",-1,slice);
  const times=word=>{
   const groups=[];
   for(const r of slice.filter(r=>r.wx.includes(word))){
    if(!groups.length||diff(r.stamp,groups.at(-1).at(-1).stamp)!==1)groups.push([]);
    groups.at(-1).push(r);
   }
   return groups.map(synRange).join(", ");
  };
  const fog=times("Sương mù"),dz=times("Mưa phùn"),mist=times("Sương mờ");
  const desc=[];
  desc.push(q.title);

  if(ok(q.w)&&Math.abs(q.w)>=.005)desc.push(q.w>0?"Dòng lên ở 700 hPa":"Dòng giáng ở 700 hPa");
  if(fog)desc.push("khả năng sương mù lúc "+fog);
  if(mist)desc.push("khả năng sương mờ lúc "+mist);
  if(dz)desc.push("khả năng mưa phùn lúc "+dz);
  const wet=extreme("a",1,slice);
  if(wet?.a>0)desc.push("mưa đến "+numVN(wet.a,wet.a<.1?2:1)+" mm/giờ");
  if(!q.count)desc[0]="Chưa có nhận định khu vực";
  return '<div class="synblock"><b>'+synRange(slice)+'</b><span>'+desc.join(" · ")+'</span><span>'+(v?badge(v).replace(".",","):"—")+'</span></div>';
 }).join("");
}
function periodBrief(hours){
 const sample=hours.filter(r=>diff(r.stamp,hours[0].stamp)<24);
 const q=synStats(sample),site=esc(data.sites[data.code].name);
 const at=r=>synTime(r)+" "+date(r.stamp);
 const v=extreme("v",-1,sample),b=extreme("b",-1,sample);
 const impacts=[];
 for(const wx of ["Sương mù","Sương mờ","Mưa phùn","Mưa rào","Dông"]){
  const matches=sample.filter(r=>r.wx.includes(wx));
  if(matches.length)impacts.push(wx+" có thể xuất hiện từ "+at(matches[0])+".");
 }
 if(!impacts.length){
  const rain=extreme("a",1,sample);
  if(rain?.a>0)impacts.push("Lượng mưa lớn nhất "+numVN(rain.a,rain.a<.1?2:1)+" mm trong giờ kết thúc lúc "+at(rain)+".");
 }
 if(v)impacts.push(v.cap?"Tầm nhìn dự báo từ 10 km.":"Tầm nhìn thấp nhất "+vis(v).replace(".",",")+" lúc "+at(v)+".");
 if(b)impacts.push("Chân mây ước tính thấp nhất "+fmt(b.b)+" "+cu()+" lúc "+at(b)+".");
 const first=sample[0],last=sample.at(-1);
 const changes=[];
 for(const block of timeBlocks(sample)){
  const stats=synStats(block);
  if(stats.title!==changes.at(-1)?.title)changes.push({when:at(block[0]),title:stats.title});
 }
 const evolution=changes.length>1?'<div class="phaseList"><b>Chuyển biến dự kiến</b>'+changes.map(c=>'<div><time>'+c.when+'</time><span>'+c.title+'</span></div>').join("")+'</div>':"";
 return `<article class="brief"><div class="briefTime">Nhận định từ ${at(first)} đến ${at(last)} · Giờ Việt Nam</div>
 <h3>${q.count?q.title:"Chưa đủ dữ liệu nhận định hình thế"}</h3>
 <p>${interpretation(sample,q)}</p>
 ${evolution}<p class="briefSite"><b>Tại ${site}</b> · ${impacts.join(" ")||"Chưa đủ số liệu tại sân bay."}</p></article>`;
}
function renderSynoptic(){
 const box=$("outlook"),active=box.querySelector("details.synDay[open]")?.dataset.day;
 const days=new Map;
 for(const r of view){
  if(r.stamp<current)continue;
  const d=r.stamp.slice(0,10);
  if(!days.has(d))days.set(d,[]);
  days.get(d).push(r);
 }
 if(!days.size){box.innerHTML="<p>Không có giờ dự báo trong khoảng này. Chọn hôm nay hoặc một ngày sắp tới.</p>";return}
 const first=days.has(active)?active:days.keys().next().value;
 const dayRows=[...days].map(([d,rs])=>({d,rs,q:synStats(rs)}));
 const coverage=dayRows.reduce((s,x)=>s+x.q.count,0),total=dayRows.reduce((s,x)=>s+x.rs.length,0);
 const status=data.regionalError?"Hình thế khu vực · "+data.regionalError:data.regionalKey&&!data.regional?"Đang dùng dự báo tại sân bay. Mở hình thế để xem thêm các tầng khí quyển.":coverage?"ECMWF IFS 0,25° · "+coverage+"/"+total+" giờ có áp suất · Chỉ tính giờ dự báo":"Thiếu trường IFS khu vực. Chỉ hiển thị dự báo tại sân bay.";
 const opened=box.querySelector(".synDay[open] .evidence[open]")?.closest(".synDay").dataset.day;
 box.innerHTML=periodBrief([...days.values()].flat())+'<h3 class="daysTitle">Diễn biến theo ngày</h3>'+dayRows.map(({d,rs,q})=>{
  const v=extreme("v",-1,rs);
  return `<details class="synDay" name="synDay" data-day="${d}" ${d===first?"open":""}>
  <summary><span>${date(d)}<small>${synRange(rs)}</small></span><strong>${q.title}</strong><span>${v?badge(v).replace(".",","):"—"}<small>Thấp nhất</small></span></summary>
  <div class="dayForecast"><div>${dayRows.length>1?'<h3>Nhận định khu vực</h3><p>'+interpretation(rs,q)+'</p>':""}
  <h3>Tác động tại ${esc(data.sites[data.code].name)}</h3><p>${synImpact(rs)}</p>
  <details class="evidence" ${opened===d?"open":""}><summary>Số liệu từ mặt đất đến 500 hPa</summary><div class="synfields">${synEvidence(rs,q)}</div></details></div>
  <div><h3>Diễn biến 6 giờ · Tầm nhìn thấp nhất</h3>${synWindows(rs)}</div></div></details>`;
 }).join("")+`<p class="synstatus">${esc(status)}</p><details class="synHelp"><summary>Căn cứ và giới hạn nhận định</summary><p>Tên hình thế là suy luận thử nghiệm. Dấu hiệu rãnh cần dải áp thấp hơn hai hàng kề ít nhất 0,5 hPa trên ba kinh tuyến liền nhau gần ô sân bay ở quá nửa số mốc lưới có trong khoảng. Rìa vùng áp cao phía Bắc được gợi ý khi chênh áp Bắc–Nam trong ô từ 2 hPa. Xu thế mạnh lên hoặc suy yếu ở rìa áp cao cần cả biến áp và biến đổi chênh áp Bắc–Nam cùng chiều, lần lượt từ 1,5 và 0,5 hPa trong 24 giờ. Không suy ra tâm áp hay hướng dịch chuyển chỉ từ biến áp. IFS dùng chung 25 điểm. Hoàn lưu tại khu vực là trung bình của bốn góc ô 5° chứa sân bay. Thiếu góc nào thì bỏ trường đó trong giờ tương ứng. So sánh áp suất đã quy về mực biển. Xu thế dùng cùng giờ cách 24 giờ. Mỗi trị số trung bình cần ít nhất một nửa số mốc trong khoảng. Mực khí áp nằm dưới địa hình mô hình được bỏ qua.</p>
 <p>Hội tụ ngang 700 hPa ước lượng từ chênh lệch gió giữa bốn điểm. Giờ ẩm và nâng được tính khi RH ≥70%, dòng lên ≥0,03 m/s và hội tụ ≥0,5 × 10⁻⁵ s⁻¹ cùng xuất hiện. Dấu hiệu không khí lạnh cần áp tăng ≥1,5 hPa, phía Bắc cao hơn phía Nam ≥1 hPa, nhiệt độ 850 hPa giảm ≥1,5°C và gió Bắc hoặc Đông Bắc ở mực này.</p>
 <p>Đây là các tiêu chí thử nghiệm. Lưới thưa chưa đủ xác định vị trí front, trục rãnh, tâm áp hay dải hội tụ nhiệt đới. Địa hình có thể ảnh hưởng chênh lệch áp suất. Tác động tại sân bay lấy từ bảng dự báo từng giờ. Cần đối chiếu bản đồ synop và bản tin chính thức, nhất là ở hạn xa.</p></details>`;
}
