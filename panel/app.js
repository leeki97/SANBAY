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
const wind=v=>!ok(v)?null:$("wind").value==="m/s"?v/3.6:v,wu=()=>$("wind").value,cu=()=>$("cloud").value;
const cloud=v=>ok(v)&&v>=0?v*(cu()==="m"?.3048:1):null,spd=v=>fmt(v,wu()==="m/s"?1:0);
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
let section="hourly";
function updateJumps(){
 $("txTrial").hidden=section!=="hourly"||data?.code!=="VVTX";
 for(const button of nav.children){
  const id=button.dataset.target, active=id===section;
  $(id==="synoptic"?"outlookGrid":id).hidden=!active;
  button.setAttribute("aria-controls",id);
  if(active)button.setAttribute("aria-current","page");
  else button.removeAttribute("aria-current");
 }
 for(const id of ["timePicker","hourDetails","siteVis3"])if($(id))$(id).hidden=section!=="hourly";
 for(const el of document.querySelectorAll(".periodTools,#coverage"))el.hidden=section==="verify";
}
function goToSection(id){
 section=id;
 updateJumps();
 if(id==="charts")renderChart();
 if(id==="hourly")revealHour();
 if(id==="synoptic"){renderGrid();renderSynoptic()}
 page.scrollTop=0;
}
nav.onclick=e=>{const button=e.target.closest("button");if(button)goToSection(button.dataset.target)};
$("backTop").onclick=()=>{page.scrollTop=0};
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
 $("site").value=a.code; $("docs").hidden=!a.docs;
 if(a.error){nav.hidden=true;clearInterval(timer);data=null;$("loading").hidden=false;$("loading").innerHTML=esc(a.error)+' <button id="retry">Thử lại</button>';$("retry").onclick=()=>request(a.code,true);$("content").hidden=true;return}
 if(data?.code!==a.code){siteVisManual=null;siteVisOff=false;$("siteVis3")?.remove();day="";archiveObs={};$("file").value="";$("report").textContent="";$("past").checked=false;$("page").scrollTop=0}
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
$("txTrial").onclick=()=>{if(!pending&&data?.code==="VVTX")send({code:"VVTX",txTrial:true})};
$("docs").onclick=()=>{$("menu").close();send({code:$("site").value,docs:true})};
$("reload").onclick=()=>{$("menu").close();request($("site").value,true)};
$("home").onclick=()=>{if(!data||pending)return;day="";$("past").checked=false;refresh();$("table").scrollTop=0;goToSection(section)};
for(const k of ["wind","cloud"]){
 $(k).value=pref(k,$(k).value);
 $(k).onchange=()=>{save(k,$(k).value);if(data)refresh(true)};
}
$("today").onclick=()=>{day=current.slice(0,10);$("past").checked=false;refresh()};
$("past").onchange=()=>{day="";refresh()};
$("day").onchange=()=>{day=$("day").value;if(day)$("past").checked=false;refresh()};
const smallScreen=matchMedia("(max-width: 960px)");
let groupChosen=false;
function fitLayout(){
 if(!groupChosen)$("group").selectedIndex=smallScreen.matches?1:0;

 if(data)renderTable(true);
}
fitLayout();
smallScreen.addEventListener("change",fitLayout);
$("group").onchange=()=>{groupChosen=true;renderTable(true);$("table").scrollLeft=0};
function revealHour(){
 const el=$("table").querySelector('.hour[data-i="'+index+'"]');
 if(!el)return;
 el.closest(".date").open=true;
 const box=$("table");
 box.scrollTop+=el.getBoundingClientRect().top-box.getBoundingClientRect().top-86;
}
function showReading(){
 const r=view[index];
 $("timePicker").classList.toggle("empty",!r);
 $("hourBack").disabled=!r||index===0;
 $("hourForward").disabled=!r||index===view.length-1;
 $("focusHour").value=String(index);
 $("scope").textContent=r?r.kind+(r.stamp===current?" · Hiện tại":""):"Không có giờ dự báo trong kỳ này.";
 $("summary").innerHTML=r?cards(r):"";
 $("table").querySelector(".picked")?.classList.remove("picked");
 if(r)$("table").querySelector('.hour[data-i="'+index+'"]')?.classList.add("picked");
}
function pickHour(i){
 if(!view[i])return;
 index=i;
 showReading();
 $("graph").readHour?.(i);
}
$("focusHour").onchange=e=>pickHour(Number(e.target.value));
$("hourBack").onclick=()=>pickHour(index-1);
$("hourForward").onclick=()=>pickHour(index+1);
$("summary").onclick=e=>{
 const button=e.target.closest("button[data-chart]");
 if(!button)return;
 type=Number(button.dataset.chart);
 goToSection("charts");
};
// Từng sân bay · hiệu chỉnh theo quan trắc tại sân bay, chỉ trong phiên đang xem.
function siteVisBase(obs, model, lead) {
 if(!Number.isFinite(obs)||obs<0||obs>10000||!Number.isFinite(model)||model<0||
    !Number.isInteger(lead)||lead<1||lead>3)return null;
 const a=obs===9999?10000:obs, p=Math.min(10000,model);
 if(p<200 && a>=p)return model;
 if(a<1000) {
  if(lead===1)return a;
  const k=.05*(lead-1);
  return Math.round(Math.exp((1-k)*Math.log(a+50)+k*Math.log(p+50))-50);
 }
 const w=[.85,.65,.45][lead-1];
 return Math.round(w*a+(1-w)*p);
}
// Dùng giờ địa phương của mốc dự báo, chỉ lấy quan trắc trước giờ phát báo.
function siteVisEstimate(obs,model,lead,code,hour,previous=null){
 const base=siteVisBase(obs,model,lead);
 if(base===null)return null;
 const a=obs===9999?10000:obs;
 const b=previous===9999?10000:previous;
 const paired=Number.isFinite(b)&&b>=0&&b<=10000;
 if(model<200 && (a>=6000 || (paired && a>=3000 && b>=3000 && a>=.75*b)))
  return Math.min(999,Math.round(Math.sqrt((model+100)*a)));
 if(base<1000 && ["VVPL","VVTX","VVVH"].includes(code) && hour>=1 && hour<=8
   && a>=500 && a<1000 && (paired ? (b>=1.2*a || (b<1000 && a<=1.25*b))
                                   : (a<=700 && hour>=4 && hour<=7)))
  return Math.min(base,Math.round(a*(.42+.03*(lead-1))));
 return base;
}
// Hạn 4–10 tính từ thời điểm quan trắc. Không thay đổi bản lưu dự báo nền.
function extendedVis(obs,model,lead,code,hour,previous=null){
 if(lead<=3)return siteVisEstimate(obs,model,lead,code,hour,previous);
 const valid=x=>Number.isFinite(x)&&x>=0&&x<=10000;
 if(!valid(obs)||!Number.isFinite(model)||model<0||!Number.isInteger(lead)||lead>10)return null;
 if(model<200)return model;
 const a=obs===9999?10000:obs,b=valid(previous)?(previous===9999?10000:previous):a;
 const m=Math.min(model,10000), w=.32-.04*(lead-4);
 const z=Math.round(Math.exp((1-w)*Math.log(m+100)+w*Math.log(.8*a+.2*b+100))-100);
 const dawn=hour===6||hour===7;
 if(code==="VVPL"){
  if(lead>=7&&dawn&&m>=500&&m<1000&&a<=8000)return Math.round(250+.08*m+.01*a);
  if((hour<4||hour>8)&&a>=3500&&b>=3000&&m<500)return Math.round(Math.sqrt(m*1900));
  if(lead===4&&dawn&&m>=1000&&m<1800&&a<=6000)return Math.round(Math.sqrt(m*380));
  if(hour>=10&&hour<=20&&m>=500&&m<1000&&a>=5000&&b>=4000)return Math.round(Math.sqrt(m*a));
 }
 // Ngoài các trường hợp đã thử, giữ phân loại dưới 500 m và 1 km.
 return (z<500)!==(model<500)||(z<1000)!==(model<1000)||z===10000&&model>=10000?model:z;
}
function localVisibility(obs,model,lead,code,hour,previous,rain,spread){
 const base=extendedVis(obs,model,lead,code,hour,previous);
 if(!Number.isFinite(rain)||rain<0||!Number.isFinite(spread)||base===null||!Number.isFinite(previous)||previous<0||previous>10000)return base;
 const a=obs===9999?10000:obs,b=previous===9999?10000:previous;
 const early=hour>=1&&hour<=7;
 // Two clear observations reduce confidence in a very low model estimate.
 if(lead<=6&&base<500&&(!early||spread>=1.5||code==="VVTX")&&a>=6000&&b>=6000&&a>=.8*b&&Number.isFinite(rain)&&rain>=0&&rain<=1){
  return Math.round(Math.sqrt((base+50)*a));
 }
 if(lead<=5&&base>=3000&&base<5000&&a>=8000&&b>=8000&&Number.isFinite(spread)&&spread>=2&&rain>0&&rain<=1)
  return Math.round(Math.sqrt(base*a));
 if(early&&lead<=5&&base>=500&&Number.isFinite(rain)&&rain>=0&&rain<=.2){
  if(a<500&&a<=1.25*b&&model<=9000)return Math.min(base,Math.round(a*1.1));
  if(code==="VVTX"&&lead<=4&&a>=500&&a<=1800&&b>=a*1.2&&model<=8000)
   return Math.min(base,Math.round(a*Math.max(.25,Math.pow(a/b,lead))));
 }
 return base;
}
// QC2 shadow nowcast. Keep the archived baseline and present a separate comparison.
function qc2Nowcast(baseline,observed,lead){
 if(![1,2,3].includes(lead)||!ok(baseline)||!ok(observed)||baseline<0||observed<0)return null;
 const base=Math.min(10000,baseline),o=observed===9999?10000:Math.min(10000,observed);
 if(base<3000&&o>base)return base;
 const w=[.85,.65,.45][lead-1];
 return Math.round(o<1000?Math.pow(o+50,w)*Math.pow(base+50,1-w)-50:w*o+(1-w)*base);
}
// VVTX METAR v1 — conservative short-range persistence, evaluated against December METAR.
// The source must be an actual, fresh surface visibility report or explicit BKN/OVC.
// It does not estimate vertical visibility (VV), RVR, or a new fog event from a clear report.
function vvtxVisNowcast(model,observed,lead){
 if(!ok(model)||model<0||!ok(observed)||observed<0||observed>10000||!ok(lead)||lead<=0||lead>1)return null;
 const o=observed>=9999?10000:observed;
 const m=Math.min(10000,model);
 return m<3000&&m<o?Math.round(m):Math.round(o);
}
function vvtxCeilingNowcast(model,observed,lead){
 if(!ok(model)||model<0||model>60000||!ok(observed)||observed<0||observed>60000||!ok(lead)||lead<=0||lead>1)return null;
 return Math.round(model<1000&&model<observed?model:observed);
}
function vvtxObservationFresh(clock,observed){
 const age=diff(clock,observed);
 return ok(age)&&age>=0&&age<=1.5;
}
function vvtxHistory(r){return r.mos_values?.["vvtx-historical-v1"]||null;}
function vvthHistory(r){return r.mos_values?.["vvth-historical-v1"]||null;}
function terrainHistory(r){return r.mos_values?.["terrain-physics-v1"]||null;}
function fogPhysics(r){return r.mos_values?.["fog-physics-v2"]||null;}
function fogRisk(x){return ({forecast_below:"Dưới ngưỡng",strong:"Tín hiệu rõ",watch:"Theo dõi",no_signal:"Chưa có tín hiệu",unknown:"Thiếu dữ liệu"})[x]||"—";}
function stationHistory(r){return fogPhysics(r)||(data.code==="VVTH"?vvthHistory(r):data.code==="VVTX"?vvtxHistory(r):terrainHistory(r));}
const fogMode={model_fog:"Mô hình có sương mù",radiation:"Sương mù bức xạ / tích tụ lạnh",marine_advection:"Bình lưu ẩm từ biển",terrain_upslope:"Dòng ẩm lên địa hình",highland_cloud:"Mây thấp cao nguyên",cold_surface_advection:"Bình lưu qua mặt lạnh",drizzle_stratus:"Mưa phùn / mây tầng",rain_attenuation:"Suy giảm tầm nhìn do mưa",moist_visibility_watch:"Theo dõi mù ẩm",none:"Chưa đủ tín hiệu vật lý"};
function terrainRisk(h){return ({strong:"Tín hiệu rõ",watch:"Theo dõi",no_signal:"Chưa có tín hiệu",unknown:"Thiếu dữ liệu"})[h?.low_cloud_signal]||"—";}
const terrainMechanism={radiation:"Sương bức xạ",marine_advection:"Bình lưu ẩm từ biển",terrain_upslope:"Dòng ẩm lên địa hình",highland_cloud:"Mây thấp cao nguyên",cold_surface_advection:"Bình lưu qua mặt lạnh",drizzle_stratus:"Mưa phùn / mây tầng",none:"Chưa đủ tín hiệu vật lý"};
function historySite(){return Boolean(data.code);}
function vvtxModelCeiling(r){const h=vvtxHistory(r);return h?h.ceiling_ft:r.mos_values?.ceiling;}
function showVvtxNowcast(box,obs,clock){
 if(!obs||!vvtxObservationFresh(clock,obs.s)){
  box.textContent="Chưa có METAR mới trong 90 phút. Dùng dự báo nền (gồm MOS lịch sử nếu đủ điều kiện); không cần METAR để chạy nền và không suy ra trần mây từ chân mây.";
  return;
 }
 let body="";
 const labelVis=v=>ok(v)?(v>=9999?"≥10 km":fmt(v)+" m"):"—";
 const labelCeil=v=>ok(v)?fmt(v)+" ft":"—";
 for(const r of rows.filter(r=>r.stamp>clock&&diff(r.stamp,obs.s)>0&&diff(r.stamp,obs.s)<=1)){
  const lead=diff(r.stamp,obs.s),m=vvtxModelCeiling(r);
  const v=vvtxVisNowcast(r.v,obs.a,lead);
  const c=vvtxCeilingNowcast(m,obs.ceiling,lead);
  if(!ok(v)&&!ok(c))continue;
  r.vvtxNowcastVis=v;r.vvtxNowcastCeiling=c;r.vvtxNowcastObservedAt=obs.s;
  body+='<div style="border-top:1px solid #a6b9c2;padding:8px 0"><b>'+stamp(r.stamp)+' · +'+Math.round(lead*60)+' phút</b><div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:5px;padding:5px 0"><span>Tầm nhìn</span><span>'+labelVis(r.v)+'</span><b>'+labelVis(v)+'</b><span>Trần mây</span><span>'+labelCeil(m)+'</span><b>'+labelCeil(c)+'</b></div></div>';
 }
 box.innerHTML='<div>'+esc(obs.src)+' · '+full(obs.s)+' · '+labelVis(obs.a)+(ok(obs.ceiling)?" · BKN/OVC "+labelCeil(obs.ceiling):" · Chưa có độ cao BKN/OVC")+'</div>'+
 (body?'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:5px;margin-top:9px"><b>Yếu tố</b><b>Mô hình</b><b>Nowcast</b></div>'+body:"<p>Không có giờ đích trong 60 phút sau quan trắc. Dùng dự báo mô hình.</p>")+
 '<small>VVTX METAR v1 · Tham khảo 0–60 phút. Tầm nhìn và trần mây dự báo nền không bị ghi đè. Trần mây nowcast chỉ tính từ BKN/OVC nhập tay; để trống nếu chỉ có FEW/SCT, CAVOK, VV hoặc thiếu báo cáo. Chưa kiểm chứng đủ ca cực thấp hay sương mới hình thành.</small>';
}
const qcFog={missing:"Thiếu dữ liệu",none:"Chưa có tín hiệu bão hòa",saturation_only:"Gần bão hòa, chưa rõ cơ chế",radiation:"Lạnh bức xạ, gió yếu",advection:"Bình lưu ẩm trên bề mặt lạnh hoặc từ biển",drizzle_stratus:"Mưa phùn, mây tầng",highland_cloud:"Mây thấp cao nguyên",precipitation_or_convection:"Mưa hoặc đối lưu"};
const qcCeiling={unknown:"Chưa đủ căn cứ",model_clear:"Mô hình báo quang mây",possible_obscuration:"Có thể che khuất bầu trời; không suy ra VV",low_deck_estimate:"Ứng viên trần mây thấp",low_deck_signal:"Có tín hiệu mây thấp, chưa xác định độ cao",uncertain_low_cover:"Độ phủ mây thấp chưa rõ",no_low_deck_signal:"Chưa có tín hiệu trần mây thấp (không loại trừ mây cao)"};
const qcReason={missing:"Thiếu dữ liệu",single_model:"Chỉ có một nguồn",protect_low_visibility:"Bảo toàn tầm nhìn thấp",agree_lower_and_physical:"Nhiều nguồn giảm cùng tín hiệu vật lý",agree_clear_and_dry:"Nhiều nguồn quang và không khí khô",keep_baseline:"Giữ nền"};
const qcRain={unknown:"Thiếu dữ liệu",drizzle:"Mưa phùn theo mã mô hình",rain:"Có tín hiệu mưa",dry_signal:"Chưa có tín hiệu mưa",inconsistent_drizzle_amount:"Mã mưa phùn mâu thuẫn lượng mưa"};
const qcConv={unknown:"Thiếu dữ liệu",model_thunder:"Mô hình báo dông",ingredients:"Ẩm, bất ổn và nâng đồng thời",no_ingredients_signal:"Chưa có đồng thời các dấu hiệu"};
let siteVisManual=null, siteVisOff=false;
function showSiteVis(){
 let el=$("siteVis3");

 if(!el){
  el=document.createElement("details");el.className="box";el.id="siteVis3";el.style.marginTop="10px";
  $("hourDetails").after(el);
  if(data.code==="VVTX")el.open=true;
  el.innerHTML=`<summary id="vvTitle">Tầm nhìn 10 giờ tới</summary>
  <form id="vvForm" style="display:flex;flex-wrap:wrap;align-items:end;gap:8px;margin:10px 0">
  <label>Giờ VN<br><select id="vvAt"></select></label>
  <label>Tầm nhìn (m)<br><input required type="number" min="0" max="10000" step="1" inputmode="numeric" id="vvVal" style="width:116px;padding:9px;border-radius:7px;border:1px solid #9eb7c2;font:inherit"></label>
  <label id="vvPrevLabel">Trước đó 1 giờ (m, tùy chọn)<br><input id="vvPrev" type="number" min="0" max="10000" step="1" inputmode="numeric" style="width:125px;padding:9px;border-radius:7px;border:1px solid #9eb7c2"></label>
  <label id="vvCeilingLabel" hidden>Trần mây BKN/OVC (ft AGL, tùy chọn)<br><input id="vvCeiling" type="number" min="0" max="60000" step="100" inputmode="numeric" style="width:125px;padding:9px;border-radius:7px;border:1px solid #9eb7c2"></label>
  <button type="submit">Tính lại</button><button type="button" id="vvClear">Tắt</button></form>
  <div id="vvResult" aria-live="polite"></div>
  <small id="vvHelp">METAR tự động được xử lý ở Adaptive V3. Mục này chỉ so sánh số đo nhập tay. Giờ đo giữ nguyên dự báo gốc, chỉ chỉnh các mốc trong 10 giờ sau quan trắc. 9999 hoặc CAVOK quy về ≥10 km. Không nhập RVR. Số nhập chỉ dùng trong phiên này. Bản thử nghiệm dùng số đo gần nhất và xu thế nếu có. Sương có thể hình thành hoặc tan nhanh hơn dự báo.</small>`;
  $("vvForm").onsubmit=e=>{
   e.preventDefault();
   if(!$("vvVal").value.trim())return;
   siteVisManual={s:$("vvAt").value,a:Number($("vvVal").value),prev:$("vvPrev").value===""?null:Number($("vvPrev").value),ceiling:data.code==="VVTX"&&$("vvCeiling").value!==""?Number($("vvCeiling").value):null,src:"Nhập tay"};
   siteVisOff=false;refresh(true);
  };

 }
 const clock=data.now.slice(0,16), isVvtx=data.code==="VVTX";
 $("vvCeilingLabel").hidden=!isVvtx;
 $("vvPrevLabel").hidden=isVvtx;
 $("vvPrev").disabled=isVvtx;
 $("vvCeiling").disabled=!isVvtx;
 if(isVvtx)$("vvHelp").textContent="Nhập METAR mới nhất theo giờ VN (kể cả mốc 30 phút). Nhập tầm nhìn thịnh hành, không nhập RVR. 9999/CAVOK = ≥10 km; trần mây là lớp BKN hoặc OVC thấp nhất. Số đo chỉ lưu trong phiên. Nếu nguồn tự động không có VVTX, cần nhập tay.";
 const start=isVvtx?Math.floor(Date.parse(clock+"Z")/1800000)*1800000:Date.parse(current+"Z");
 const times=(isVvtx?[0,.5,1,1.5]:[0,1,2]).map(h=>new Date(start-h*3600000).toISOString().slice(0,16));
 const select=$("vvAt");
 if(select.options[0]?.value!==times[0]){
  select.innerHTML=times.map(s=>`<option value="${s}">${full(s)}</option>`).join("");
  $("vvVal").value=$("vvPrev").value=$("vvCeiling").value="";
 }
 if(siteVisManual&&!times.includes(siteVisManual.s))siteVisManual=null;
 const choices=[];
 for(const s of isVvtx?[]:times){
  const a=archiveObs[s]?.[0], b=data.pairs?.find(r=>r.stamp===s)?.obs?.[0];
  if(ok(a)&&a>=0&&a<=10000)choices.push({s,a,src:"CSV"});
  else if(ok(b)&&b>=0&&b<=10000)choices.push({s,a:b,src:"Kho quan trắc"});
 }
 for(const {s,a} of data.metar||[]){
  if(Number.isFinite(a)&&a>=0&&a<=10000&&!choices.some(x=>x.s===s))
   choices.push({s,a,src:"METAR tự động"});
 }
 choices.sort((x,y)=>y.s.localeCompare(x.s));
 const latest=choices.find(x=>isVvtx?vvtxObservationFresh(clock,x.s):x.src!=="METAR tự động"||(diff(clock,x.s)>=0&&diff(clock,x.s)<=1.5));
 if(siteVisManual && latest && latest.s>siteVisManual.s)siteVisManual=null;
 const obs=siteVisOff?null:siteVisManual;
 $("vvClear").textContent=siteVisOff?"Bật":"Tắt";
 $("vvClear").onclick=()=>{siteVisManual=null;siteVisOff=!siteVisOff;$("vvVal").value=$("vvPrev").value=$("vvCeiling").value="";refresh(true)};
 const box=$("vvResult");
 if(isVvtx){
  $("vvTitle").textContent="VVTX · Nowcast METAR tối đa 60 phút"+(siteVisOff?" · Đã tắt":"");
  if(siteVisOff){box.textContent="Đã tắt nowcast. Dùng dự báo mô hình.";return;}
  showVvtxNowcast(box,obs,clock);return;
 }
 $("vvTitle").textContent="So sánh METAR thủ công (không ghi đè) · "+data.code+(siteVisOff?" · Đã tắt":data.metarError?" · Lỗi đọc METAR":" · Chưa có METAR mới");
 if(!obs){box.textContent=siteVisOff?"Đang dùng dự báo gốc. Nhấn Bật để dùng quan trắc.":"Đang dùng dự báo gốc. Cần METAR tại sân bay trong 90 phút qua hoặc số đo bổ sung.";return}
 const measured=obs.a===9999?10000:obs.a;
 $("vvTitle").textContent=data.code+" · "+obs.src+" "+full(obs.s)+" · "+(measured===10000?"≥10 km":measured+" m")+" · Dự báo 10 giờ tới";
 const previous=obs.prev??choices.find(x=>diff(obs.s,x.s)===1)?.a??null;
 const targets=rows.filter(r=>(obs.src==="METAR tự động"?r.stamp>clock:r.stamp>=current)&&diff(r.stamp,obs.s)>0&&diff(r.stamp,obs.s)<=10);
 let body="";
 for(const r of targets){
  if(r.mos_values?.quality_control?.direct_visibility_only || !ok(r.v))continue;
  const lead=diff(r.stamp,obs.s);
  r.qcNowcastTrial=qc2Nowcast(r.v,obs.a,lead);
  if(ok(r.qcNowcastTrial))r.qcNowcastObservedAt=obs.s;
  const v=localVisibility(obs.a,r.v,Math.ceil(diff(r.stamp,obs.s)),data.code,Number(r.stamp.slice(11,13)),previous,r.a,Number.isFinite(r.t)&&Number.isFinite(r.td)?r.spread:null);
  if(v===null)continue;
  if(v===r.v || (v===10000 && r.v>=10000)){
   body+='<div style="display:grid;grid-template-columns:1fr 1fr 1.3fr;padding:6px 0"><span>'+stamp(r.stamp)+'</span><span>'+esc(vis(r))+'</span><span>Giữ gốc</span></div>';
   continue;
  }
  const original=vis(r);
  body+='<div style="display:grid;grid-template-columns:1fr 1fr 1.3fr;padding:6px 0;align-items:center"><span>'+stamp(r.stamp)+'</span><span>'+esc(original)+'</span><b>'+esc(v>=10000?"≥10 km":fmt(v)+" m")+'</b></div>';
 }
 box.innerHTML=body?'<div>'+obs.src+' · '+full(obs.s)+' · '+(obs.a>=9999?"≥10 km":obs.a+' m')+'</div><div style="display:grid;grid-template-columns:1fr 1fr 1.3fr;margin-top:10px"><b>Giờ</b><b>Gốc</b><b>Hiệu chỉnh</b></div>'+body+'<small>Hiệu chỉnh thử nghiệm. Hai số đo cách nhau 1 giờ giúp xét xu hướng khi mưa nhẹ hoặc sương sớm. Thọ Xuân và Pleiku có quy tắc riêng. Mây, mưa và nhãn hiện tượng giữ nguyên. Nếu sương mù mới hình thành, số đo trước đó có thể khiến dự báo cao quá.</small>':"Chưa có mốc dự báo phù hợp trong 10 giờ sau quan trắc.";
}


function showAdaptiveV3(){
 let el=$("adaptiveV3Panel");
 if(!el){
  el=document.createElement("details");el.className="box";el.id="adaptiveV3Panel";el.style.marginTop="10px";el.open=true;
  $("hourDetails").after(el);
 }
 const v=data.adaptiveV3;
 if(!v){
  el.innerHTML="<summary>Adaptive Physics–MOS V3.0 · "+esc(data.code)+"</summary><p>Chưa có bản V3 phù hợp phiên dự báo hiện tại. Dùng nguyên Physics–MOS nền.</p>";return;
 }
 const o=v.observation||{}, validation=v.verification||{}, replay=validation.replay||{}, gate=validation.prospective||{};
 const obsLabel=ok(o.visibility_m)?(o.visibility_m>=9999?"≥10 km":fmt(o.visibility_m)+" m"):"—";
 const label=v.status==="validated_visibility"?"Tầm nhìn đã đạt cổng kiểm định":v.status==="shadow"?"Ứng viên đang kiểm chứng":v.status==="no_metar"?"Chưa có METAR mới":"Giữ dự báo nền";
 const val=(x,u)=>ok(x)?numVN(x)+" "+u:"—";
 const fields=[["visibility_m","Tầm nhìn","m"],["temperature_c","Nhiệt độ","°C"],["dewpoint_c","Điểm sương","°C"],["ceiling_ft","Trần BKN/OVC","ft"]];
 let html="<summary>Adaptive Physics–MOS V3.0 · "+esc(label)+"</summary>";
 html+="<p>"+esc(data.code)+" · Bản V3 "+esc(full(v.local_issue))+" · "+esc(v.source_status||"")+"</p>";
 if(v.local_observation){
  html+="<p><b>METAR "+esc(full(v.local_observation))+"</b> · Tầm nhìn "+esc(obsLabel)+" · T "+esc(val(o.temperature_c,"°C"))+" · Td "+esc(val(o.dewpoint_c,"°C"))+" · Gió "+esc(val(o.wind_speed_ms,"m/s"))+" · QNH "+esc(val(o.qnh_hpa,"hPa"))+"</p>";
  if(o.raw)html+='<p style="overflow-wrap:anywhere;font-family:monospace">'+esc(o.raw)+'</p>';
 }
 if((v.rows||[]).length){
  for(const h of v.rows){
   const b=h.baseline||{},c=h.candidate||{};
   html+='<div style="padding:8px 0;border-top:1px solid #a6b9c2"><b>'+esc(full(h.stamp))+'</b>';
   for(const [k,n,u] of fields){
    if(!ok(c[k]))continue;
    const approved=(v.active_fields||[]).includes(k);
    const text=x=>k==="visibility_m"&&x>=9999?"≥10 km":val(x,u);
    html+='<div style="display:grid;grid-template-columns:1.3fr 1fr 1fr;gap:5px"><span>'+n+'</span><span>'+esc(text(b[k]))+'</span><b>'+esc(text(c[k]))+(approved?" ✓":" · thử nghiệm")+'</b></div>';
   }
   if(ok(c.wind_u_ms)&&ok(c.wind_v_ms)&&ok(b.wind_u_ms)&&ok(b.wind_v_ms)){
    const wind=(a,z)=>fmt(Math.hypot(a,z))+" m/s "+fmt((Math.atan2(-a,-z)*180/Math.PI+360)%360)+"°";
    html+='<div style="display:grid;grid-template-columns:1.3fr 1fr 1fr;gap:5px"><span>Gió vectơ</span><span>'+esc(wind(b.wind_u_ms,b.wind_v_ms))+'</span><b>'+esc(wind(c.wind_u_ms,c.wind_v_ms))+' · thử nghiệm</b></div>';
   }
   html+="</div>";
  }
 }
 if(replay.n>0)html+="<p><b>Đối chiếu lưu trữ (hồi cứu):</b> "+esc(String(replay.n))+" cặp · MAE tầm nhìn "+esc(val(replay.mae_baseline,"m"))+" → "+esc(val(replay.mae_candidate,"m"))+". Không dùng hồi cứu để tự bật hiệu chỉnh.</p>";
 else html+="<p>Chưa đủ cặp dự báo / METAR hồi cứu.</p>";
 html+="<p>Kiểm định tiến cứu: "+esc(String(gate.n||0))+" cặp; dưới 3 km: "+esc(String(gate["3000"]?.events||0))+"; dưới 1 km: "+esc(String(gate["1000"]?.events||0))+". "+(gate.eligible?"Đạt điều kiện tầm nhìn.":"Chưa đạt cổng kiểm định.")+"</p>";
 html+="<small>Chỉ dùng METAR đúng sân bay trong 90 phút, ứng viên tối đa 3 giờ từ quan trắc. QNH chỉ hiển thị quan trắc, không đối chiếu với áp suất mặt đất. Không thay METAR/TAF chính thức.</small>";
 el.innerHTML=html;
}
function applyVerifiedAdaptiveV3(){
 const v=data.adaptiveV3;
 if(!v||v.status!=="validated_visibility"||!v.active_fields?.includes("visibility_m")||!v.verification?.prospective?.eligible)return;
 for(const h of v.rows||[]){
  const row=rows.find(r=>r.stamp===h.stamp&&r.stamp>data.now.slice(0,16));
  const b=h.baseline?.visibility_m,c=h.candidate?.visibility_m;
  if(!row||!ok(row.v)||!ok(b)||!ok(c)||c<0||c>10000||Math.abs(Math.min(row.v,10000)-b)>1)continue;
  if(b<3000&&c>b)continue;
  row.adaptiveBaselineM=row.v;row.v=row.visibility_m=c;row.cap=c>=10000;
  row.vis_source="Adaptive V3 · METAR đã đạt kiểm định";
 }
}

function refresh(keep=false){
 const selected=view[index]?.stamp;
 rows=data.hours.map(f=>({...f,wx:f.mos_values?.fog_context?.kind==="Kèm mưa phùn"?"Sương mù · Mưa phùn":f.wx,v:f.visibility_m,cap:f.station_calibrated&&ok(f.visibility_m)&&f.visibility_m>=10000,
  c:stationHistory(f)?.ceiling_ft,b:cloud(f.estimated_cloud_base_ft),top:cloud(f.estimated_cloud_top_ft),w:wind(f.wind_speed_10m),g:wind(f.wind_gusts_10m),
  dir:ok(f.wind_direction_10m)?String(Math.round(f.wind_direction_10m)%360).padStart(3,"0")+"°":"—",t:f.temperature_2m,td:f.dew_point_2m,
  rh:f.relative_humidity_2m,spread:ok(f.temperature_2m)&&ok(f.dew_point_2m)?f.temperature_2m-f.dew_point_2m:null,ts:f.thunder_probability,p:f.pop_calibrated,a:f.amount,low:f.cloud_cover_low}));
 applyVerifiedAdaptiveV3();
 showSiteVis();
 showAdaptiveV3();
 const lengths=[24,48,72,120,240];
 selectTabs("ranges",["24 giờ","48 giờ","72 giờ","5 ngày","10 ngày"],day?-1:lengths.indexOf(range),i=>{range=lengths[i];day="";refresh()});
 const pool=rows.filter(r=>{const n=diff(r.stamp,current);return n<range&&n>=($("past").checked?-24:0)});
 const days=[...new Set(rows.map(r=>r.stamp.slice(0,10)))];
 if(!days.includes(day))day="";
 $("day").innerHTML='<option value="">Toàn kỳ</option>'+days.map(d=>`<option value="${d}">Ngày ${date(d)}</option>`).join("");
 $("day").value=day;
 view=day?rows.filter(r=>r.stamp.startsWith(day)):pool;
 $("today").setAttribute("aria-pressed",String(day===current.slice(0,10)));
 const pastCount=view.filter(r=>r.stamp<current).length;
 $("coverage").textContent=day||$("past").checked?
  (day?dayCoverage(day,view):pastCount+"/24 giờ đã qua"+(pastCount<24?" · Kho chưa cung cấp đủ giờ":""))+
  (pastCount?" · Giờ đã qua dùng dự báo lưu hoặc dữ liệu mô hình, không phải quan trắc.":""):"";
 const incomplete=view.filter(r=>r.mos_values?.quality_control?.missing?.length).length;
 if(incomplete)$("coverage").textContent+=($("coverage").textContent?" · ":"")+incomplete+"/"+view.length+" giờ có biến thiếu hoặc không hợp lệ (—)";
 $("count").textContent= (day?view.length+"/24":!$("past").checked&&view.length!==range?view.length+"/"+range:view.length)+" giờ";
 $("count").classList.toggle("partial",!day&&!$("past").checked&&view.length!==range);
 const ref=view.find(r=>r.stamp>=current)||view[0];
 $("focusHour").innerHTML=view.map((r,i)=>`<option value="${i}">${full(r.stamp)}</option>`).join("");
 $("period").textContent=view.length?full(view[0].stamp)+" – "+full(view.at(-1).stamp):"";
 updateJumps();if(section==="synoptic"){renderGrid();renderSynoptic()}
 index=Math.max(0,view.findIndex(r=>r.stamp===(keep?selected:ref?.stamp)));
 renderTable(keep);showReading();if(section==="charts")renderChart();compare();
 const counts=key=>{const c=new Map;for(const r of view)c.set(r[key],1+(c.get(r[key])||0));return [...c].map(([k,v])=>esc(k)+" ("+v+" giờ)").join(" · ")};
 $("sources").innerHTML=`<p>Nhiệt độ · ${counts("temp_source")}</p><p>Gió · ${counts("wind_source")}</p><p>Tầm nhìn · ${counts("vis_source")}</p>
 <p>Ở hạn 12–72 giờ tính từ phiên IFS, PBL hiệu chỉnh tầm nhìn, chân mây và xác suất mưa. Giữ dự báo nền khi thiếu dữ liệu, tầm nhìn dưới 3 km hoặc từ 10 km (riêng tầm nhìn), chân mây từ 1.000 ft trở xuống (riêng mây). Lượng mưa mm là tổng mô hình trong giờ trước mốc hiển thị; chân mây ước tính không phải trần mây BKN/OVC đo được. Hiệu chỉnh chưa được xác nhận để sử dụng cho quyết định bay.</p>
 <p>IFS (ECMWF), ICON và GFS được ghép theo từng giờ có dữ liệu. MOS hiệu chỉnh IFS theo METAR lịch sử tại sân bay. Nhiệt độ, điểm sương và tốc độ gió dùng trung vị các nguồn có số liệu. Tầm nhìn ưu tiên IFS, sau đó ICON, GFS và Best Match nếu có giá trị hợp lệ. Chân mây là ước tính, không đồng nghĩa với trần mây.</p>
 <p>Adaptive Physics–MOS V3: ứng viên METAR theo từng sân bay, tối đa 3 giờ; chỉ tầm nhìn vượt cổng kiểm định tiến cứu mới được dùng. Mọi dữ liệu nền và ứng viên được lưu riêng.</p><p>QC2: tín hiệu trần mây thấp và phương án tầm nhìn đồng thuận/quan trắc 1–3h được hiển thị riêng trong Chi tiết từng giờ, chưa thay thế dự báo nền. VVTX: MOS lịch sử tháng 12 hiệu chỉnh trực tiếp dự báo nền 0–48h khi đầu vào hợp lệ; không cần METAR thời gian thực, không tự vượt ngưỡng dưới 3 km hoặc 1.000 ft. Riêng VVTX, METAR v1 giới hạn 60 phút sau số đo và hiển thị tầm nhìn, trần mây BKN/OVC bên cạnh mô hình, không ghi đè dự báo nền. Mức đồng thuận giữa các mô hình không phải xác suất dự báo đúng.</p>
 <p>Chọn Hôm nay hoặc một ngày cụ thể để xem từ 00h đến 23h. Hình thế phân tích theo khung 6 giờ. Hiệu chỉnh tầm nhìn theo hoàn lưu, mùa và địa hình đang thử nghiệm, chưa kiểm định độc lập.</p>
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
 const card=(label,val,desc,key,chart=({v:0,b:1,w:2,t:4})[key])=>{
  const contents=`<span class="metric">${label}</span><b>${val}${key?trend(r,key):""}</b><small>${desc}</small>`;
  return chart===undefined?`<div class="card">${contents}</div>`:`<button class="card" data-chart="${chart}" title="Xem biểu đồ" aria-description="Mở biểu đồ theo giờ">${contents}</button>`;
 };
 return card("Tầm nhìn",badge(r),(r.vis_source==="IFS + METAR"?"IFS · Hiệu chỉnh trạm":esc(r.vis_source))+(ok(r.vvtxNowcastVis)?" · METAR 1h: "+(r.vvtxNowcastVis>=9999?"≥10 km":fmt(r.vvtxNowcastVis)+" m"):""),"v")+card("Chân mây ước tính",fmt(r.b)+" "+cu(),r.mos_values?.quality_control?.cloud==="clear"?"Không mây theo mô hình":r.mos_values?.quality_control?.cloud==="conflict"?"Dữ liệu mây mâu thuẫn":r.mos_values?.quality_control?.cloud==="missing"?"Thiếu dữ liệu mây":"Mây thấp "+fmt(r.low)+"%","b")+
 (historySite()?card("Trần mây BKN/OVC",ok(r.c)?fmt(r.c)+" ft AGL":"—",stationHistory(r)?(ok(r.c)?"MOS · ước tính":"Chưa đủ tín hiệu trần mây"):"Ngoài phạm vi hiệu chỉnh / chưa cập nhật",null):"")+
 (!fogPhysics(r)&&data.code==="VVTH"&&vvthHistory(r)?card("Trần mây dưới 3000 ft",vvthHistory(r).ceiling_low_signal===true?"Có tín hiệu":vvthHistory(r).ceiling_low_signal===false?"Chưa có tín hiệu":"Thiếu dữ liệu","Cảnh báo thống kê · không phải quan trắc",null):"")+
 (!fogPhysics(r)&&terrainHistory(r)?card("Nguy cơ mây thấp",terrainRisk(terrainHistory(r)),esc(terrainHistory(r).profile)+" · chưa kiểm chứng METAR",null):"")+
 (fogPhysics(r)?card("Tầm nhìn dưới 3 km",fogRisk(fogPhysics(r).visibility_3km_signal),esc(fogMode[fogPhysics(r).evidence?.mode]||"Chưa đủ dữ liệu"),null)+
  card("Tầm nhìn dưới 1 km",fogRisk(fogPhysics(r).visibility_1km_signal),"Dự báo / tín hiệu · không phải quan trắc",null)+
  card("Trần mây dưới 3000 ft",fogRisk(fogPhysics(r).ceiling_3000ft_signal),"AGL · không phải xác suất",null)+
  card("Trần mây dưới 1000 ft",fogRisk(fogPhysics(r).ceiling_1000ft_signal),"AGL · không phải xác suất",null):"")+
 card("Gió 10 m · "+wu(),r.dir+" / "+spd(r.w),"Giật "+spd(r.g)+" "+wu(),"w")+
 card("Hiện tượng",esc(r.wx),esc(r.mos_values?.fog_context?.kind || ("Mây tổng "+fmt(r.cloud_cover)+"%")))+
 card("Nhiệt / điểm sương (°C)",fmt(r.t,1)+" / "+fmt(r.td,1),"RH "+fmt(r.rh)+"% · Δ "+fmt(r.spread,1)+"°C","t")+
 card("Mưa / dông (%)",fmt(r.p)+"% / "+fmt(r.ts)+"%",fmt(r.a,1)+" mm trong giờ",null,3);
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
 if(r.siteVisSource)fields.push(["Tầm nhìn gốc",r.siteVisOriginal],["Quan trắc dùng hiệu chỉnh",full(r.siteVisSource)]);
 const m=r.mos_values||{}, fog=m.fog_context||{}, qc=m.quality_control;
 const d=m.aviation_v2;
 if(d){
  const e=d.ensemble||{}, c=d.ceiling||{}, p=d.precipitation||{};
  fields.push(["QC2 · cơ chế sương/mây",qcFog[d.fog_signal]||"—"],
   ["Trần mây thấp · thử nghiệm",qcCeiling[c.state]||"—"],
   ["Độ cao ứng viên trần mây AGL",ok(c.estimated_ft)?fmt(cloud(c.estimated_ft))+" "+cu():"—"],
   ["LCL khối khí sát đất (không phải trần mây)",ok(c.parcel_lcl_ft)?fmt(cloud(c.parcel_lcl_ft))+" "+cu():"—"],
   ["Tầm nhìn nền trước nowcast",ok(d.visibility_baseline_m)?fmt(d.visibility_baseline_m)+" m":"—"],
   ["Tầm nhìn đồng thuận thử nghiệm",ok(d.visibility_trial_m)?fmt(d.visibility_trial_m)+" m · "+(qcReason[d.visibility_trial_reason]||""):"—"],
   ["Tầm nhìn thành viên",Object.entries(e.visibility_members_m||{}).map(([k,v])=>k+" "+(v>=10000?"≥10 km":fmt(v)+" m")).join(" · ")||"Thiếu"],
   ["Độ chênh nhiệt mô hình",ok(e.temp_range_c)?fmt(e.temp_range_c,1)+"°C":"—"],
   ["Ẩm 850 hPa · nội suy lưới thưa",ok(d.regional_point?.rh850)?fmt(d.regional_point.rh850)+"%":"—"],
   ["Gió vector · tham khảo",ok(e.wind_vector_kmh)?fmt(wind(e.wind_vector_kmh),1)+" "+wu()+" / "+(ok(e.wind_direction_deg)?fmt(e.wind_direction_deg)+"°":"—"):"—"],
   ["Đồng thuận vector gió",ok(e.wind_coherence)?fmt(e.wind_coherence*100)+"% (không phải xác suất)":"—"],
   ["Mưa · điều kiện đối lưu",(qcRain[p.rain]||"—")+" · "+(qcConv[p.convection]||"—")]);
 }
 if(data.code==="VVTX"){
  const h=vvtxHistory(r);
  if(h){
   fields.push(["Tầm nhìn trước hiệu chỉnh mùa đông",ok(h.visibility_before_m)?fmt(h.visibility_before_m)+" m":"—"]);
   fields.push(["Tầm nhìn nền hiệu chỉnh lịch sử",ok(h.visibility_after_m)?fmt(h.visibility_after_m)+" m":"—"]);
   fields.push(["Trần mây dự báo BKN/OVC",ok(h.ceiling_ft)?fmt(h.ceiling_ft)+" ft AGL":"Chưa đủ tín hiệu; không đồng nghĩa với trời quang"]);
   fields.push(["Phạm vi MOS lịch sử VVTX", "Tháng 12 · 0–48h tính từ bản thu NWP · không cần METAR trực tiếp"]);
  }
  fields.push(["Trần mây MOS BKN/OVC trước hiệu chỉnh",ok(m.ceiling)?fmt(m.ceiling)+" ft AGL":"—"]);
  if(ok(r.vvtxNowcastVis))fields.push(["VVTX METAR v1 · tầm nhìn",fmt(r.vvtxNowcastVis)+" m · "+full(r.vvtxNowcastObservedAt)]);
  if(ok(r.vvtxNowcastCeiling))fields.push(["VVTX METAR v1 · trần mây",fmt(r.vvtxNowcastCeiling)+" ft AGL · "+full(r.vvtxNowcastObservedAt)]);
 }
 if(data.code==="VVTH"){
  const h=vvthHistory(r);
  if(h){
   fields.push(["Tầm nhìn trước hiệu chỉnh VVTH",ok(h.visibility_before_m)?fmt(h.visibility_before_m)+" m":"—"],
    ["Tầm nhìn nền hiệu chỉnh VVTH",ok(h.visibility_after_m)?fmt(h.visibility_after_m)+" m":"—"],
    ["Trần mây BKN/OVC (MOS cũ giữ nguyên)",ok(h.ceiling_ft)?fmt(h.ceiling_ft)+" ft AGL":"Chưa đủ tín hiệu; không đồng nghĩa với trời quang"],
    ["Nguy cơ trần mây dưới 3000 ft",h.ceiling_low_signal===true?"Có tín hiệu":h.ceiling_low_signal===false?"Chưa có tín hiệu":"Thiếu dữ liệu"],
    ["Điểm tín hiệu (không phải xác suất)",ok(h.ceiling_low_risk_score)?fmt(h.ceiling_low_risk_score,2):"—"],
    ["Phạm vi MOS lịch sử VVTH","Tháng 10–12 · 0–48h từ bản thu NWP · không cần METAR trực tiếp"]);
  }
 }
 const deep=fogPhysics(r);
 if(deep)fields.push(["FogPhysics v2 · địa hình",deep.profile+" · độ chênh mẫu 5–15 km "+fmt(deep.sample_relief_m)+" m"],
  ["Cơ chế vật lý",fogMode[deep.evidence?.mode]||"—"],
  ["Thiếu hụt hơi nước (hPa)",fmt(deep.evidence?.vpd_hpa,2)],
  ["Tầm nhìn nền / sau hiệu chỉnh",fmt(deep.visibility_before_m)+" / "+fmt(deep.visibility_after_m)+" m"],
  ["Ngưỡng tầm nhìn 3 km / 1 km",fogRisk(deep.visibility_3km_signal)+" / "+fogRisk(deep.visibility_1km_signal)],
  ["Ngưỡng trần mây 3000 / 1000 ft AGL",fogRisk(deep.ceiling_3000ft_signal)+" / "+fogRisk(deep.ceiling_1000ft_signal)],
  ["Trần mây MOS BKN/OVC",ok(deep.ceiling_ft)?fmt(deep.ceiling_ft)+" ft AGL":"Chưa đủ bằng chứng độ cao"],
  ["Kiểm chứng",deep.validation==="local_archive_checked"?"Đối chiếu mẫu METAR lưu trữ; không phải xác nhận độ chính xác chung":"Vật lý và NWP · chưa có METAR đối chiếu tại trạm"],
  ["Miền áp dụng","0–48h từ bản thu NWP · không cần METAR trực tiếp"],
  ["Giới hạn",deep.visibility_reason==="validation_hold"?"Giữ tầm nhìn nền theo kết quả kiểm chứng":"Đồng thuận NWP và vật lý; VVTX có MOS tháng 12 riêng. Tín hiệu không phải xác suất"]);
 const terrain=terrainHistory(r);
 if(terrain&&!deep)fields.push(["Địa hình tại sân bay",terrain.profile+" · độ chênh mẫu 5–15 km "+fmt(terrain.sample_relief_m)+" m"],
  ["Cơ chế theo giờ",(terrainMechanism[terrain.mechanism]||"—")+" · "+terrain.season],
  ["Tầm nhìn trước / sau địa hình",fmt(terrain.visibility_before_m)+" / "+fmt(terrain.visibility_after_m)+" m"],
  ["Nguy cơ mây thấp",terrainRisk(terrain)+" · không phải độ cao hoặc xác suất"],
  ["Trần mây MOS BKN/OVC",ok(terrain.ceiling_ft)?fmt(terrain.ceiling_ft)+" ft AGL · MOS cũ giữ nguyên":"Chưa đủ tín hiệu trần mây"],
  ["Phạm vi","0–48h từ bản thu NWP · hiệu chỉnh vật lý · chưa kiểm chứng METAR tại trạm"],
  ["Địa hình mẫu","Open-Meteo / Copernicus DEM · không phải cao độ đường băng"]);
 if(ok(r.qcNowcastTrial))fields.push(["Nowcast QC2 1–3h · đối chiếu",fmt(r.qcNowcastTrial)+" m · "+full(r.qcNowcastObservedAt)]);

 if(qc){
  fields.push(["Kiểm soát chất lượng",qc.missing?.length?("Thiếu hoặc không hợp lệ: "+qc.missing.length+" biến"):"Đủ biến đầu vào đã kiểm tra"]);
  if(qc.direct_visibility_only)fields.push(["Hiệu chỉnh tầm nhìn","Dùng trực tiếp hoặc chưa có dữ liệu; không hiệu chỉnh"]);
  if(qc.cloud!=="estimated")fields.push(["Chân mây",({clear:"Không mây theo mô hình",missing:"Thiếu biến",conflict:"Dữ liệu mâu thuẫn"})[qc.cloud]]);
  if(qc.missing?.length)fields.push(["Biến bị thiếu",qc.missing.join(", ")]);
 }

 if(m.pbl_main){
  const f=m.pbl_main;
  fields.push(["Hiệu chỉnh PBL · +"+fmt(f.lead)+" giờ",(f.local?"Theo trạm":"Theo địa hình · chưa kiểm chứng")+(f.direct?" · IFS":" · Phối hợp")]);
 }
 if(data.mistTrial?.hits?.some(h=>h[0]===stamp(r.stamp).slice(0,2)+"h "+date(r.stamp)))fields.push(["Mù ẩm · Thử nghiệm","Có tín hiệu 1–<3 km"]);
 const adj=m.regime_visibility;
 if(adj)fields.push(["Hiệu chỉnh thử nghiệm",adj.reason+" · "+adj.season+" · "+adj.terrain],["Trước hiệu chỉnh",fmt(adj.before)+" m"]);
 if(fog.kind)fields.push(["Sương mù · nhận dạng thử nghiệm",fog.kind]);
 if(ok(fog.rain6)||ok(fog.rain24))fields.push(["Mưa 6 giờ / 24 giờ",[fog.rain6,fog.rain24].map(v=>ok(v)?fmt(v,2)+" mm":"—").join(" / ")]);
 if(ok(fog.soil))fields.push(["Ẩm đất 0–1 cm · mô hình",fmt(fog.soil,3)+" m³/m³"]);
 if(ok(fog.change))fields.push(["Thay đổi ẩm đất 6 giờ",(fog.change>0?"+":"")+fmt(fog.change,3)+" m³/m³"]);
 if(ok(fog.skin))fields.push(["Nhiệt độ mặt đất",fmt(fog.skin,1)+" °C"]);
 return '<div class="detail">'+fields.map(([l,v])=>`<div><small>${esc(l)}</small><b>${esc(v)}</b></div>`).join("")+"</div>";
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
  if(Number.isInteger(i))$("graph").readHour?.(i,true);
 });
}
bindTable($("table"));
$("table").onpointerleave=()=>$("graph").readHour?.(index,true);
function renderTable(keep=false){
 const box=$("table"),x=box.scrollLeft,y=box.scrollTop,opened=new Set([...box.querySelectorAll("details[open]")].map(e=>e.dataset.k));
 const compact=$("group").selectedIndex===1;
 box.classList.toggle("compact",compact);
 const groups=["v b w a g ts t td p","v b w a","p ts a rh v g w t td","t td rh spread v w b a","v b c c3 c1 w g low rh","v v3 v1 c c3 c1 w low rh spread"];
 const keys=["wx",...groups[$("group").selectedIndex].split(" ")];
 const labels={v:"Tầm nhìn",c:"Trần mây|ft AGL",cr:data.code==="VVTH"?"Tín hiệu|dưới 3000 ft":"Nguy cơ|mây thấp",v3:"Tín hiệu|dưới 3 km",v1:"Tín hiệu|dưới 1 km",c3:"Trần mây|dưới 3000 ft",c1:"Trần mây|dưới 1000 ft",b:"Chân mây|"+cu(),w:"Gió|"+wu(),g:"Giật|"+wu(),ts:"Dông|%",p:"Mưa|%",a:"Mưa|mm",low:"Mây thấp|%",rh:"Ẩm|%",t:"Nhiệt|°C",td:"Điểm sương|°C",spread:"T − Td|°C",wx:"Hiện tượng"};
 const cell=v=>"<span>"+v+"</span>";
 const head='<div class="row head">'+cell("Giờ")+keys.map(k=>cell(labels[k].replace("|","<small>")+(labels[k].includes("|")?"</small>":""))).join("")+"</div>";
 let result="",last="";
 view.forEach((r,i)=>{
  const d=r.stamp.slice(0,10),old=r.stamp<current;
  if(last!==d){
   if(last)result+="</details>";
   result+=`<details class="date" data-k="${d}" ${(keep?opened.has(d):!i||current.startsWith(d))?"open":""}><summary>${date(d)}/${d.slice(0,4)}</summary>${head}`;last=d;
  }
  const format=k=>k==="v"?badge(r):["v3","v1","c3","c1"].includes(k)?fogRisk(fogPhysics(r)?.[({v3:"visibility_3km_signal",v1:"visibility_1km_signal",c3:"ceiling_3000ft_signal",c1:"ceiling_1000ft_signal"})[k]]):k==="cr"?(data.code==="VVTH"?(vvthHistory(r)?.ceiling_low_signal===true?"Có":vvthHistory(r)?.ceiling_low_signal===false?"Không":"—"):terrainRisk(terrainHistory(r))):k==="w"?r.dir+(compact?"<br>":" ")+spd(r.w):k==="g"?spd(r.g):k==="wx"?esc(r.wx):fmt(r[k],["t","td","a","spread"].includes(k)?1:0);
  result+=`<details class="hour ${i===index?"picked":""} ${old?"old":r.stamp===current?"now":""}" data-i="${i}" data-k="${r.stamp}" ${keep&&opened.has(r.stamp)?"open":""}><summary class="row">${cell(stamp(r.stamp)+(old?"<br><small>"+(r.kind==="Dự báo đã lưu"?"Đã lưu":"Mô hình")+"</small>":""))}${keys.map(k=>cell(format(k))).join("")}</summary>${detail(r)}</details>`;
 });
 box.innerHTML=result?result+"</details>":"—";box.scrollTop=keep?y:0;box.scrollLeft=keep?x:0;
 box.querySelectorAll(".hour").forEach((el,i)=>el.querySelector("summary").onclick=()=>pickHour(i));
}
function download(name,lines){
 const url=URL.createObjectURL(new Blob(["\ufeff",lines.join("\r\n")],{type:"text/csv;charset=utf-8"}));
 const link=document.createElement("a");link.href=url;link.download=name+".csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),3000);
}
$("csv").onclick=()=>{
 if(!view.length)return;
 const output=view.map(r=>{
  const {mos_values,...forecast}=data.hours[rows.indexOf(r)];
  return {san_bay:data.code,...forecast,qc_phien_ban:mos_values?.quality_control?.version,qc_may:mos_values?.quality_control?.cloud,qc_bien_thieu:mos_values?.quality_control?.missing?.join(";"),qc_tam_nhin_truc_tiep:mos_values?.quality_control?.direct_visibility_only,qc2_tam_nhin_m:mos_values?.aviation_v2?.visibility_trial_m,qc2_co_che_suong:mos_values?.aviation_v2?.fog_signal,qc2_tran_may_ft:mos_values?.aviation_v2?.ceiling?.estimated_ft,qc2_tran_may_trang_thai:mos_values?.aviation_v2?.ceiling?.state,qc2_lcl_ft:mos_values?.aviation_v2?.ceiling?.parcel_lcl_ft,qc2_tam_nhin_thanh_vien:JSON.stringify(mos_values?.aviation_v2?.ensemble?.visibility_members_m||{}),vvtx_mos_lich_su_phien_ban:vvtxHistory(r)?.version,vvtx_tam_nhin_truoc_m:vvtxHistory(r)?.visibility_before_m,vvtx_tam_nhin_hieu_chinh_m:vvtxHistory(r)?.visibility_after_m,vvtx_tran_may_bkn_ovc_ft:vvtxHistory(r)?.ceiling_ft,vvtx_tran_may_trang_thai:vvtxHistory(r)?.ceiling_state,vvth_mos_lich_su_phien_ban:vvthHistory(r)?.version,vvth_tam_nhin_truoc_m:vvthHistory(r)?.visibility_before_m,vvth_tam_nhin_hieu_chinh_m:vvthHistory(r)?.visibility_after_m,vvth_tran_may_bkn_ovc_ft:vvthHistory(r)?.ceiling_ft,vvth_tran_may_trang_thai:vvthHistory(r)?.ceiling_state,vvth_tin_hieu_tran_may_thap:vvthHistory(r)?.ceiling_low_signal,vvth_diem_tran_may_thap:vvthHistory(r)?.ceiling_low_risk_score,terrain_phien_ban:terrainHistory(r)?.version,terrain_kiem_chung:terrainHistory(r)?.validation,terrain_khu_vuc:terrainHistory(r)?.profile,terrain_dia_hinh_m:terrainHistory(r)?.sample_relief_m,terrain_che_chan:terrainHistory(r)?.sample_shelter,terrain_co_che:terrainHistory(r)?.mechanism,terrain_tam_nhin_truoc_m:terrainHistory(r)?.visibility_before_m,terrain_tam_nhin_sau_m:terrainHistory(r)?.visibility_after_m,terrain_ly_do:terrainHistory(r)?.visibility_reason,terrain_tran_may_ft:terrainHistory(r)?.ceiling_ft,terrain_tran_may_trang_thai:terrainHistory(r)?.ceiling_state,terrain_nguy_co_may_thap:terrainHistory(r)?.low_cloud_signal,fog_phien_ban:fogPhysics(r)?.version,fog_kiem_chung:fogPhysics(r)?.validation,fog_co_che:fogPhysics(r)?.evidence?.mode,fog_tam_nhin_truoc_m:fogPhysics(r)?.visibility_before_m,fog_tam_nhin_sau_m:fogPhysics(r)?.visibility_after_m,fog_tin_hieu_duoi_3000m:fogPhysics(r)?.visibility_3km_signal,fog_tin_hieu_duoi_1000m:fogPhysics(r)?.visibility_1km_signal,fog_tin_hieu_tran_may_duoi_3000ft:fogPhysics(r)?.ceiling_3000ft_signal,fog_tin_hieu_tran_may_duoi_1000ft:fogPhysics(r)?.ceiling_1000ft_signal,fog_tran_may_mos_ft:fogPhysics(r)?.ceiling_ft,vvtx_metar_nowcast_m:r.vvtxNowcastVis,vvtx_metar_ceiling_ft:r.vvtxNowcastCeiling,vvtx_metar_observed_at:r.vvtxNowcastObservedAt,qc2_nowcast_m:r.qcNowcastTrial,qc2_nowcast_observed_at:r.qcNowcastObservedAt,tam_nhin_hien_thi_m:r.v,gio_quan_trac_hieu_chinh:r.siteVisSource||"",...Object.fromEntries(["wet","dz","ts","bkn","base","ceiling"].map(k=>["mos_"+k,mos_values?.[k]])),["gio_"+wu()]:spd(r.w),["giat_"+wu()]:spd(r.g),["chan_may_"+cu()]:fmt(r.b),["dinh_may_"+cu()]:fmt(r.top),gioi_han_10km:r.cap};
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
 }catch{if(a!==data)return;archiveObs={};$("report").textContent="Không nhận tệp. Kiểm tra mã sân bay, giờ VN tròn YYYY-MM-DDTHH:00, số liệu và cột theo mẫu."}
 siteVisManual=null;siteVisOff=false;refresh(true);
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



