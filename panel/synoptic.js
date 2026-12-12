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
 const moist=has(rh,80),deep=moist&&has(mid,70);
 const together=points.filter(q=>has(q.conv,.5)&&has(q.w700,.03)&&has(q.rh700,70)).length;
 const signals=[];
 if(cold)signals.push("Khả năng không khí lạnh tăng cường");
 else if(has(ns,2)&&["Bắc","Đông Bắc"].includes(f.dir))signals.push("Áp cao hơn ở phía Bắc, gió "+f.dir+" tầng thấp");
 else if(ok(dp)&&dp<=-1.5)signals.push("Khí áp giảm so với hôm trước");
 else if(has(dp,1.5))signals.push("Khí áp tăng so với hôm trước");
 if(together>=Math.max(2,minimum))signals.push("Hội tụ và nâng trong lớp ẩm 700 hPa");
 if(!signals.length&&f.dir)signals.push("Gió "+f.dir+" ở 850 hPa");
 if(!signals.length)signals.push(ok(p)?"Trường áp khu vực":"Chưa đủ dữ liệu vùng");
 if(moist)signals.push(deep?"Ẩm ở cả 850 và 700 hPa":ok(mid)&&mid<60?"Tầng thấp ẩm, tầng giữa khô hơn":"Tầng thấp ẩm");
 return {p,dp,t,dt,f,f7,f5,ns,ew,rh,mid,w,conv,z,dz,together,title:signals.join(" · "),count:points.filter(q=>ok(q.p)).length};
}
function interpretation(rs,q){
 const parts=[];
 if(!q.count)return "Chưa có dữ liệu khu vực đủ để nhận định hình thế.";
 const high=q.f.dir&&["Bắc","Đông Bắc"].includes(q.f.dir)&&q.ns>=2;
 if(high)parts.push("Khí áp phía Bắc cao hơn phía Nam, đi kèm gió "+q.f.dir+" ở 850 hPa. Hình thế này phù hợp với ảnh hưởng của khối khí từ phía Bắc.");
 else if(ok(q.dp)&&ok(q.dt)&&q.dp>=1.5&&q.dt<=-1.5)parts.push("Áp tăng và nhiệt độ ở 850 hPa giảm. Cần kiểm tra thêm hướng gió và trường áp phía Bắc trước khi kết luận có không khí lạnh.");
 if(ok(q.mid)&&q.rh>=80&&q.mid<60){
  parts.push("Lớp ẩm tập trung ở tầng thấp. Không khí khô hơn ở 700 hPa"+(ok(q.w)&&q.w<-.005?" và chuyển động đi xuống":"")+" ít thuận lợi cho mây phát triển theo chiều thẳng đứng.");
  if(rs.some(r=>r.wx.includes("Mưa phùn")))parts.push("Dự báo tại sân bay có mưa phùn. Cần chú ý các giờ chân mây hạ thấp.");
 }else if(q.together>=2){
  parts.push("Gió hội tụ, không khí ẩm và đi lên cùng xuất hiện ở 700 hPa trong "+q.together+" giờ, thuận lợi cho mây phát triển. Chỉ riêng các dấu hiệu này chưa đủ kết luận có dông.");
 }else if(q.rh>=80)parts.push("Độ ẩm ở 850 hPa cao. Khả năng xuất hiện sương còn phụ thuộc độ ẩm sát đất và gió tại sân bay.");
 if(ok(q.dz)&&Math.abs(q.dz)>=10)parts.push("Độ cao mặt 500 hPa "+(q.dz<0?"thấp":"cao")+" hơn hai điểm lân cận tính trung bình. Cần xem thêm bản đồ để xác định "+(q.dz<0?"rãnh":"sống")+" trên cao.");
 return parts.join(" ")||"Các trường trung bình chưa cho thấy tín hiệu rõ để xác định hệ thống chi phối. Xem diễn biến theo từng khung giờ bên dưới.";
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
function synWindows(rs){
 const blocks=[];
 for(const r of rs){
  const prev=blocks.at(-1)?.at(-1);
  if(!prev||Math.floor(+stamp(prev.stamp).slice(0,2)/6)!==Math.floor(+stamp(r.stamp).slice(0,2)/6)||diff(r.stamp,prev.stamp)!==1)blocks.push([]);
  blocks.at(-1).push(r);
 }
 return blocks.map(slice=>{
  const q=synStats(slice),v=extreme("v",-1,slice);
  const times=word=>{
   const groups=[];
   for(const r of slice.filter(r=>r.wx.includes(word))){
    if(!groups.length||diff(r.stamp,groups.at(-1).at(-1).stamp)!==1)groups.push([]);
    groups.at(-1).push(r);
   }
   return groups.map(synRange).join(", ");
  };
  const fog=times("Sương mù"),dz=times("Mưa phùn");
  const desc=[];
  if(q.f.dir)desc.push("850 hPa "+q.f.text);
  if(ok(q.w))desc.push("700 hPa "+(Math.abs(q.w)<.005?"gần như không nâng hạ":(q.w>0?"lên ":"xuống ")+numVN(Math.abs(q.w),3)+" m/s"));
  if(fog)desc.push("khả năng sương mù lúc "+fog);
  if(dz)desc.push("khả năng mưa phùn lúc "+dz);
  const wet=extreme("a",1,slice);
  if(wet?.a>0)desc.push("mưa đến "+numVN(wet.a,wet.a<.1?2:1)+" mm/giờ");
  return '<div class="synblock"><b>'+synRange(slice)+'</b><span>'+desc.join(" · ")+'</span><span>'+(v?badge(v).replace(".",","):"—")+'</span></div>';
 }).join("");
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
 box.innerHTML='<p class="synstatus">'+status+'</p>'+dayRows.map(({d,rs,q})=>{
  const v=extreme("v",-1,rs);
  return `<details class="synDay" name="synDay" data-day="${d}" ${d===first?"open":""}>
  <summary><span>${date(d)}<small>${synRange(rs)}</small></span><strong>${q.title}</strong><span>${v?badge(v).replace(".",","):"—"}<small>Thấp nhất</small></span></summary>
  <p class="synreason">${interpretation(rs,q)}</p><div class="synbody"><div class="synfields"><h3>Hoàn lưu trung bình ô lưới</h3>${synEvidence(rs,q)}</div>
  <div><h3>Tác động tại ${esc(data.sites[data.code].name)}</h3><p>${synImpact(rs)}</p><h3>Diễn biến · Tầm nhìn thấp nhất</h3>${synWindows(rs)}</div></div></details>`;
 }).join("")+`<details class="synHelp"><summary>Căn cứ và giới hạn nhận định</summary><p>IFS dùng chung 25 điểm. Hoàn lưu tại khu vực là trung bình của bốn góc ô 5° chứa sân bay. Thiếu góc nào thì bỏ trường đó trong giờ tương ứng. So sánh áp suất đã quy về mực biển. Xu thế dùng cùng giờ cách 24 giờ. Mỗi trị số trung bình cần ít nhất một nửa số mốc trong khoảng. Mực khí áp nằm dưới địa hình mô hình được bỏ qua.</p>
 <p>Hội tụ ngang 700 hPa ước lượng từ chênh lệch gió giữa bốn điểm. Giờ ẩm và nâng được tính khi RH ≥70%, dòng lên ≥0,03 m/s và hội tụ ≥0,5 × 10⁻⁵ s⁻¹ cùng xuất hiện. Dấu hiệu không khí lạnh cần áp tăng ≥1,5 hPa, phía Bắc cao hơn phía Nam ≥1 hPa, nhiệt độ 850 hPa giảm ≥1,5°C và gió Bắc hoặc Đông Bắc ở mực này.</p>
 <p>Đây là các tiêu chí thử nghiệm. Lưới thưa chưa đủ xác định vị trí front, trục rãnh, tâm áp hay dải hội tụ nhiệt đới. Địa hình có thể ảnh hưởng chênh lệch áp suất. Tác động tại sân bay lấy từ bảng dự báo từng giờ. Cần đối chiếu bản đồ synop và bản tin chính thức, nhất là ở hạn xa.</p></details>`;
}
