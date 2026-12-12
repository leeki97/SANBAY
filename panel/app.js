"use strict";
const $=id=>document.getElementById(id), esc=s=>String(s??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const save=(k,v)=>{try{localStorage.setItem("sanbay."+k,v)}catch{}};
function pref(k,def){try{return localStorage.getItem("sanbay."+k)||def}catch{return def}}
const post=(type,args={})=>parent.postMessage({isStreamlitMessage:true,type:"streamlit:"+type,...args},"*");
const send=event=>post("setComponentValue",{value:{...event,id:Date.now()},dataType:"json"});
let pending="",data,rows=[],view=[],current,range=24,type=0,day="",timer,archiveObs={},index=0;
const stamp=s=>s.slice(11,16),date=s=>s.slice(8,10)+"/"+s.slice(5,7),full=s=>stamp(s)+" · "+date(s);
const diff=(a,b)=>(Date.parse(a+"Z")-Date.parse(b+"Z"))/3600000;
const ok=Number.isFinite,fmt=(v,d=0)=>ok(v)?v.toFixed(d):"—";
const wind=v=>$("wind").value==="m/s"?v/3.6:v,wu=()=>$("wind").value,cu=()=>$("cloud").value;
const cloud=v=>v*(cu()==="m"?.3048:1),spd=v=>fmt(v,wu()==="m/s"?1:0);
const band=v=>!ok(v)?-1:v<500?0:v<1000?1:v<3000?2:v<5000?3:v<10000?4:5;
const badge=r=>'<span class="badge v'+band(r.v)+'">'+vis(r)+'</span>';
function vis(r){
 if(!ok(r.v))return "—";
 if(r.cap)return "≥10 km";
 return r.v<1000?Math.floor(r.v)+" m":+(Math.floor(r.v/10)/100).toFixed(2)+" km";
}
function selectTabs(id,names,active,cb){
 $(id).innerHTML=names.map((s,i)=>`<button class="${i===active?"on":""}" aria-pressed="${i===active}">${s}</button>`).join("");
 [...$(id).children].forEach((el,i)=>el.onclick=()=>cb(i));
}
const page=$("page"),nav=$("jumps");
function goToSection(id){
 if(id==="top")page.scrollTop=0;
 else{
  const section=$(id);
  if(!section)return;
  if(id==="verify")section.open=true;
  page.scrollTop+=section.getBoundingClientRect().top-page.getBoundingClientRect().top-10;
 }
 updateJumps();
}
function updateJumps(){
 if(nav.hidden)return;
 let active="top";
 const top=page.getBoundingClientRect().top+28;
 for(const button of nav.children){
  const target=$(button.dataset.target);
  if(target&&target.getBoundingClientRect().top<=top)active=target.id;
 }
 if(page.scrollHeight>page.clientHeight&&page.scrollTop+page.clientHeight>=page.scrollHeight-2)active="verify";
 for(const button of nav.children){
  if(button.dataset.target===active)button.setAttribute("aria-current","location");
  else button.removeAttribute("aria-current");
 }
}
nav.onclick=e=>{const button=e.target.closest("button");if(button)goToSection(button.dataset.target)};
$("backTop").onclick=()=>goToSection("top");
page.addEventListener("scroll",updateJumps,{passive:true});
function request(code,newAirport=false){
 nav.hidden=true;
 pending=code;
 $("content").hidden=true;$("loading").hidden=false;$("loading").textContent="Đang tải dự báo…";
 save("site",code);send({code,newAirport});
}
window.addEventListener("message",e=>{
 if(e.source!==parent||e.data.type!=="streamlit:render")return;
 const a=e.data.args;
 post("setFrameHeight",{height:760});
 $("site").innerHTML=Object.entries(a.sites).map(([k,v])=>`<option value="${k}">${esc(v.name)} · ${k}</option>`).join("");
 if(!a.code){
  const last=pref("site","VVTX");$("site").value=a.sites[last]?last:Object.keys(a.sites)[0];request($("site").value);return;
 }
 if(pending&&pending!==a.code){$("site").value=pending;return}
 pending="";
 $("site").value=a.code;
 if(a.error){nav.hidden=true;clearInterval(timer);data=null;$("loading").hidden=false;$("loading").innerHTML=esc(a.error)+' <button id="retry">Thử lại</button>';$("retry").onclick=()=>request(a.code,true);$("content").hidden=true;return}
 if(data?.code!==a.code){day="";archiveObs={};$("file").value="";$("report").textContent="";$("past").checked=false;$("page").scrollTop=0}
 const preserve=data?.code===a.code&&current===a.now.slice(0,13)+":00";
 data=a;current=a.now.slice(0,13)+":00";
 $("loading").hidden=true;$("content").hidden=false;
 $("backup").hidden=!(a.backup||a.airportMessage);
 $("backup").textContent=a.airportMessage||"";
 if(a.backup){
  $("backup").innerHTML=esc(a.backup)+" Đang dùng bản lưu lúc "+esc(a.updated)+" (UTC+7). "+'<button id="again">Thử lại</button>';
  $("again").onclick=()=>request(a.code,true);
 }
 $("updated").textContent=(a.backup||a.savedAirport?"Bản lưu ":"Cập nhật ")+a.updated.replace(/\/\d{4}$/,"")+" · UTC+7";
 $("clock").textContent="Giờ VN "+full(a.now);
 $("docs").hidden=!a.docs;
 $("hint").hidden=pref("hint","yes")==="no";
 nav.hidden=false;refresh(preserve);updateJumps();clearInterval(timer);
 $("gridStamp").hidden=!a.gridStamp;
 $("gridStamp").textContent=a.gridStamp||"";
 timer=setInterval(()=>{if(!document.hidden&&!pending)send({code:data.code})},300000);
});
$("site").onchange=()=>request($("site").value);
$("open").onclick=()=>$("menu").showModal();
$("legend").onclick=()=>$("key").showModal();
$("colors").innerHTML=["Dưới 500 m","500 đến dưới 1.000 m","1 đến dưới 3 km","3 đến dưới 5 km","5 đến dưới 10 km","Từ 10 km"].map((v,i)=>`<p><span class="badge v${i}">${v}</span></p>`).join("");
$("dismiss").onclick=()=>{$("hint").hidden=true;save("hint","no")};
$("docs").onclick=()=>{$("menu").close();send({docs:true})};
$("reload").onclick=()=>{$("menu").close();request($("site").value,true)};
$("home").onclick=()=>{if(!data||pending)return;day="";$("past").checked=false;refresh();$("table").scrollTop=0;goToSection("top")};
for(const k of ["wind","cloud"]){
 $(k).value=pref(k,$(k).value);
 $(k).onchange=()=>{save(k,$(k).value);if(data)refresh(true)};
}
$("past").onchange=()=>{day="";refresh()};
$("day").onchange=()=>{day=$("day").value;refresh()};
$("group").onchange=()=>renderTable(true);
function refresh(keep=false){
 const selected=view[index]?.stamp;
 rows=data.hours.map(f=>({...f,v:f.visibility_m,cap:f.station_calibrated&&f.visibility_m>=10000,
  b:cloud(f.estimated_cloud_base_ft),top:cloud(f.estimated_cloud_top_ft),w:wind(f.wind_speed_10m),g:wind(f.wind_gusts_10m),
  dir:String(Math.round(f.wind_direction_10m)%360).padStart(3,"0")+"°",t:f.temperature_2m,td:f.dew_point_2m,
  rh:f.relative_humidity_2m,spread:f.temperature_2m-f.dew_point_2m,ts:f.thunder_probability,p:f.pop_calibrated,a:f.amount,low:f.cloud_cover_low}));
 const lengths=[24,48,72,120,240];
 selectTabs("ranges",["24 giờ","48 giờ","72 giờ","5 ngày","10 ngày"],lengths.indexOf(range),i=>{range=lengths[i];day="";refresh()});
 const pool=rows.filter(r=>{const n=diff(r.stamp,current);return n<range&&n>=($("past").checked?-24:0)});
 const days=[...new Set(pool.map(r=>r.stamp.slice(0,10)))];
 if(!days.includes(day))day="";
 $("day").innerHTML='<option value="">Toàn kỳ</option>'+days.map(d=>`<option value="${d}">Ngày ${date(d)}</option>`).join("");
 $("day").value=day;
 view=pool.filter(r=>r.stamp.startsWith(day));
 $("count").textContent=(!day&&!$("past").checked&&view.length!==range?view.length+"/"+range:view.length)+" giờ";
 const ref=view.find(r=>r.stamp>=current)||view[0];
 $("scope").textContent=ref?ref.kind+" · "+full(ref.stamp)+(ref.stamp===current?" · Giờ hiện tại":""):"Chưa có dữ liệu cho khoảng đã chọn.";
 $("summary").innerHTML=ref?cards(ref):"";
 $("period").textContent=view.length?full(view[0].stamp)+" – "+full(view.at(-1).stamp):"";
 renderSynoptic();renderGrid();$("extremes").innerHTML=extremes();
 index=Math.max(0,view.findIndex(r=>r.stamp===(keep?selected:ref?.stamp)));
 renderTable(keep);renderChart();compare();
 const counts=key=>{const c=new Map;for(const r of view)c.set(r[key],1+(c.get(r[key])||0));return [...c].map(([k,v])=>esc(k)+" ("+v+" giờ)").join(" · ")};
 $("sources").innerHTML=`<p>Nhiệt độ · ${counts("temp_source")}</p><p>Gió · ${counts("wind_source")}</p><p>Tầm nhìn · ${counts("vis_source")}</p>
 <p>MOS và hiệu chỉnh IFS dùng METAR lịch sử của chính sân bay, không phải quan trắc trực tiếp. Khi có nhiều mô hình tại chỗ, nhiệt độ, điểm sương và tốc độ gió dùng trung vị. Tầm nhìn ưu tiên IFS, ICON, GFS rồi Best Match. Chân mây là ước tính, không đồng nghĩa với trần mây.</p>
 <p>Khoảng thời gian bắt đầu từ đầu giờ hiện tại. Nguồn có thể kết thúc trước khi đủ 240 giờ. Khi bật giờ đã qua, các mốc cũ được tính cả trong nhận định và cực trị. Xu thế so với giờ liền trước.</p>
 <p>Dự báo đã lưu được ghi trước hoặc đúng giờ đích. Mô hình giờ đã qua là dữ liệu truy xuất sau giờ đích. Cả hai đều không phải quan trắc. ${data.historyError?"Không đọc được lịch sử.":""}</p>`;
}
function trend(r,k){
 const i=rows.indexOf(r),prev=rows[i-1];
 if(k==="v"&&r.cap&&prev?.cap)return "";
 if(!prev||diff(r.stamp,prev.stamp)!==1||!ok(prev[k])||!ok(r[k]))return "";
 const delta=r[k]-prev[k],epsilon=k==="v"?1:k==="b"?1:.05;
 return ' <i class="trend">'+(Math.abs(delta)<epsilon?"→":delta>0?"↑":"↓")+"</i>";
}
function cards(r){
 const card=(label,val,desc,key)=>`<div class="card"><label>${label}</label><b>${val}${key?trend(r,key):""}</b><small>${desc}</small></div>`;
 return card("Tầm nhìn",badge(r),r.vis_source==="IFS + METAR"?"IFS · Hiệu chỉnh trạm":esc(r.vis_source),"v")+card("Chân mây ước tính",fmt(r.b)+" "+cu(),"Mây thấp "+fmt(r.low)+"%","b")+
 card("Gió 10 m · "+wu(),r.dir+" / "+spd(r.w),"Giật "+spd(r.g)+" "+wu(),"w")+
 card("Hiện tượng",esc(r.wx),"Mây tổng "+fmt(r.cloud_cover)+"%")+
 card("Nhiệt / điểm sương · °C",fmt(r.t,1)+" / "+fmt(r.td,1),"RH "+fmt(r.rh)+"% · Δ "+fmt(r.spread,1)+"°C","t")+
 card("Xác suất mưa / dông",fmt(r.p)+"% / "+fmt(r.ts)+"%",fmt(r.a,1)+" mm trong giờ");
}
function extreme(k,dir,list=view){return list.filter(r=>ok(r[k])).reduce((a,r)=>!a||dir*(r[k]-a[k])>0?r:a,null)}
function extremes(){
 return [["Tầm nhìn thấp nhất","v",-1,badge],["Chân mây thấp nhất","b",-1,r=>fmt(r.b)+" "+cu()],["Gió giật lớn nhất","g",1,r=>spd(r.g)+" "+wu()],["Dông cao nhất","ts",1,r=>fmt(r.ts)+"%"],["Mưa lớn nhất","a",1,r=>fmt(r.a,1)+" mm"]].map(([name,k,d,f])=>{
 const r=extreme(k,d),end=r&&view.slice(view.indexOf(r));let n=0;
 while(end&&end[n+1]&&end[n+1][k]===r[k]&&diff(end[n+1].stamp,r.stamp)===n+1)n++;
 const time=!r||(!r[k]&&d>0)||r.cap&&k==="v"?"":n&&date(r.stamp)===date(end[n].stamp)?stamp(r.stamp).slice(0,2)+"–"+full(end[n].stamp):full(r.stamp);
 return `<div class="pair">${name}<b>${r?f(r):"—"}</b><small>${time}</small></div>`;
 }).join("");
}
function detail(r){
 const fields=[
 ["Loại dữ liệu",r.kind],["Hiện tượng",r.wx],["Tầm nhìn",vis(r)],["Gió / giật",r.dir+" "+spd(r.w)+" / "+spd(r.g)+" "+wu()],
 ["Chân / đỉnh mây",fmt(r.b)+" / "+fmt(r.top)+" "+cu()],["Dạng mây",r.cloud_type_hint],
 ["Mây thấp / giữa / cao",[r.low,r.cloud_cover_mid,r.cloud_cover_high].map(x=>fmt(x)+"%").join(" / ")],
 ["Mưa / dông",fmt(r.p)+"% / "+fmt(r.ts)+"%"],["Lượng mưa",fmt(r.a,2)+" mm"],["Nhiệt / điểm sương",fmt(r.t,1)+" / "+fmt(r.td,1)+" °C"],
 ["Độ ẩm 2 m",fmt(r.rh)+"%"],["T − Td",fmt(r.spread,1)+" °C"],["RH 850 / 700 hPa",fmt(r.relative_humidity_850hPa)+"% / "+fmt(r.relative_humidity_700hPa)+"%"],
 ["Gió đứng 700 hPa (+ lên)",fmt(r.vertical_velocity_700hPa,3)+" m/s"],["CAPE",fmt(r.cape)+" J/kg"],["Áp suất bề mặt",fmt(r.surface_pressure,1)+" hPa"],
 ["Nguồn tầm nhìn",r.vis_source==="IFS + METAR"?"IFS + METAR lịch sử":r.vis_source],["Nhiệt / gió",r.temp_source+" / "+r.wind_source]];
 const m=r.mos_values||{};
 for(const [k,l] of Object.entries({wet:"Mưa",dz:"Mưa phùn",ts:"Dông",bkn:"BKN/OVC",base:"Chân mây",ceiling:"Trần BKN/OVC"})){
  if(ok(m[k]))fields.push(["MOS thử nghiệm · "+l,["base","ceiling"].includes(k)?fmt(cloud(m[k]))+" "+cu():fmt(m[k]*100,1)+"%"]);
 }
 return '<div class="detail">'+fields.map(([l,v])=>`<div><small>${l}</small><b>${esc(v)}</b></div>`).join("")+"</div>";
}
// Only capture after a drag starts. Ordinary clicks still toggle native details.
function bindTable(box){
 new ResizeObserver(()=>box.style.setProperty("--table-width",box.clientWidth+"px")).observe(box);
 let drag=null,ignoreClick=false;
 box.addEventListener("pointerdown",e=>{
  ignoreClick=false;
  if(e.pointerType!=="mouse"||e.button!==0||!e.target.closest(".row,.date>summary"))return;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:box.scrollLeft,top:box.scrollTop,active:false};
 });
 window.addEventListener("pointermove",e=>{
  if(!drag||e.pointerId!==drag.id)return;
  if(!(e.buttons&1)){stop(e);return}
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(!drag.active){
   if(Math.hypot(dx,dy)<6)return;
   drag.active=true;box.setPointerCapture(e.pointerId);
   box.classList.add("dragging");
  }
  box.scrollLeft=drag.left-dx;box.scrollTop=drag.top-dy;
 });
 function stop(e){
  if(!drag||e.pointerId!==drag.id)return;
  ignoreClick=drag.active;drag=null;box.classList.remove("dragging");
 }
 for(const event of ["pointerup","pointercancel","lostpointercapture"])window.addEventListener(event,stop);
 window.addEventListener("blur",()=>{drag=null;box.classList.remove("dragging")});
 box.addEventListener("click",e=>{
  if(ignoreClick&&e.detail){e.preventDefault();e.stopImmediatePropagation()}
  ignoreClick=false;
 },true);
 box.addEventListener("pointerover",e=>{
  const row=e.target.closest(".hour > summary");
  if(!row||drag||e.pointerType!=="mouse"||row.contains(e.relatedTarget))return;
  const i=Number(row.parentElement.dataset.i);
  if(Number.isInteger(i)&&i!==index)$("graph").readHour?.(i);
 });
}
bindTable($("table"));
function renderTable(keep=false){
 const box=$("table"),x=box.scrollLeft,y=box.scrollTop,opened=new Set([...box.querySelectorAll("details[open]")].map(e=>e.dataset.k));
 const keys=[["v","b","w","a","g","ts","t","td","p","wx"],["p","ts","a","rh","v","g","w","t","td","wx"],["t","td","rh","spread","v","w","b","a","wx"],["v","b","w","g","low","rh","t","td","a","wx"]][$("group").selectedIndex];
 const labels={v:"Tầm nhìn",b:"Chân mây|"+cu(),w:"Gió|"+wu(),g:"Giật|"+wu(),ts:"Dông|%",p:"Mưa|%",a:"Mưa|mm",low:"Mây thấp|%",rh:"Ẩm|%",t:"Nhiệt|°C",td:"Điểm sương|°C",spread:"T − Td|°C",wx:"Hiện tượng"};
 const cell=v=>"<span>"+v+"</span>";
 const head='<div class="row head">'+cell("Giờ")+keys.map(k=>cell(labels[k].replace("|","<small>")+(labels[k].includes("|")?"</small>":""))).join("")+"</div>";
 let result="",last="";
 view.forEach((r,i)=>{
  const d=r.stamp.slice(0,10),old=r.stamp<current;
  if(last!==d){
   if(last)result+="</details>";
   result+=`<details class="date" data-k="${d}" ${(keep?opened.has(d):!i)?"open":""}><summary>${date(d)}/${d.slice(0,4)}</summary>${head}`;last=d;
  }
  const format=k=>k==="v"?badge(r):k==="w"?r.dir+" "+spd(r.w):k==="g"?spd(r.g):k==="wx"?esc(r.wx):fmt(r[k],["t","td","a","spread"].includes(k)?1:0);
  result+=`<details class="hour ${old?"old":r.stamp===current?"now":""}" data-i="${i}" data-k="${r.stamp}" ${keep&&opened.has(r.stamp)?"open":""}><summary class="row">${cell(stamp(r.stamp)+(old?"<br><small>"+(r.kind==="Dự báo đã lưu"?"Đã lưu":"Đã qua")+"</small>":""))}${keys.map(k=>cell(format(k))).join("")}</summary>${detail(r)}</details>`;
 });
 box.innerHTML=result?result+"</details>":"—";box.scrollTop=keep?y:0;box.scrollLeft=keep?x:0;
 box.querySelectorAll(".hour").forEach((el,i)=>el.querySelector("summary").onclick=()=>{$("graph").readHour?.(i)});
}
function download(name,lines){
 const url=URL.createObjectURL(new Blob(["\ufeff",lines.join("\r\n")],{type:"text/csv;charset=utf-8"}));
 const link=document.createElement("a");link.href=url;link.download=name+".csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),3000);
}
$("csv").onclick=()=>{
 if(!view.length)return;
 const output=view.map(r=>{
  const {mos_values,...forecast}=data.hours[rows.indexOf(r)];
  return {san_bay:data.code,...forecast,...Object.fromEntries(["wet","dz","ts","bkn","base","ceiling"].map(k=>["mos_"+k,mos_values?.[k]])),["gio_"+wu()]:spd(r.w),["giat_"+wu()]:spd(r.g),["chan_may_"+cu()]:fmt(r.b),["dinh_may_"+cu()]:fmt(r.top),gioi_han_10km:r.cap};
 });
 const cols=Object.keys(output[0]);download(data.code+"_"+view[0].stamp.slice(0,10),[cols.join(","),...output.map(r=>cols.map(k=>'"'+String(r[k]??"").replaceAll('"','""')+'"').join(","))]);
};
const csvHeader="icao,gio_vn,tam_nhin_m,nhiet_do_c,chan_may_m";
$("sample").onclick=()=>download("METAR_mau",[csvHeader,data.code+","+current+",,,"]);
$("file").onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 const parsed={},a=data;let count=0;
 try{
  if(file.size>3000000)throw Error();
  const lines=(await file.text()).trim().split(/\r?\n/);if(a!==data)return;
  if(lines.shift().trim()!==csvHeader)throw Error();
  for(const line of lines){
   if(!line.trim())continue;
   const fields=line.split(",").map(s=>s.trim()),[code,s,...nums]=fields;
   if(code!==a.code||fields.length!==5||!/^\d{4}-\d\d-\d\dT\d\d:00$/.test(s)||!ok(Date.parse(s+"Z"))||new Date(s+"Z").toISOString().slice(0,16)!==s||s>current||parsed[s])throw Error();
   const values=nums.map(v=>v===""?null:Number(v));
   if(!values.some(ok)||values.some(v=>v!==null&&!ok(v))||values[0]<0||values[2]<0||values[1]<-90||values[1]>65)throw Error();
   parsed[s]=values;count++;
  }
  archiveObs=parsed;$("report").textContent="Đã đọc "+count+" dòng cho "+a.code+".";
 }catch{archiveObs={};$("report").textContent="Không nhận tệp. Kiểm tra mã sân bay, giờ VN tròn YYYY-MM-DDTHH:00, số liệu và cột theo mẫu."}
 compare();
};
function compare(){
 let body="";
 for(const r of data.pairs){
  const obs=archiveObs[r.stamp]||r.obs;
  [r.vis,r.temp,r.base].forEach((v,i)=>{
   if(!ok(obs[i])||!ok(v))return;
   body+="<tr>"+[full(r.stamp),["Tầm nhìn (m)","Nhiệt (°C)","Chân mây (m)"][i],fmt(obs[i],i===1?1:0),fmt(v,i===1?1:0),fmt(v-obs[i],i===1?1:0)].map(s=>"<td>"+s+"</td>").join("")+"</tr>";
  });
 }
 $("comparison").innerHTML=body?"<table><tr><th>Giờ</th><th>Yếu tố</th><th>Quan trắc</th><th>Dự báo</th><th>Sai lệch</th></tr>"+body+"</table>":"Chưa có cặp dự báo và quan trắc cùng sân bay, cùng giờ.";
}
post("componentReady",{apiVersion:1});
