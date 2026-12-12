"use strict";
let gridPending=false;
function renderGrid(){
 const grid=data.circulation;
 const el=$("scan"),status=$("scanStatus"),panel=$("gridPanel");
 el.disabled=!!(data.loadRegional||data.backup||gridPending);
 if(data.backup){panel.hidden=true;el.hidden=true;status.textContent="Bản lưu chỉ gồm dự báo tại sân bay.";return}
 if(!gridPending)status.textContent="Lưới IFS 212 điểm · Các mốc 00, 06, 12, 18 giờ Việt Nam.";
 el.onclick=()=>{
  gridPending=true;el.disabled=true;status.textContent="Đang tải trường IFS khu vực. Bạn vẫn có thể xem bảng dự báo.";
  send({code:data.code,scan:true});
 };
 if(!grid){
  panel.hidden=true;el.hidden=false;
  if(data.gridError){gridPending=false;el.disabled=false;status.textContent="Chưa tải được lưới. "+data.gridError}
  return;
 }
 gridPending=false;el.hidden=true;
 const frame=$("frame"),previous=frame.value;
 const times=view.map(r=>r.stamp).filter(t=>t>=current&&grid[t]);
 if(!times.length){
  panel.hidden=true;status.textContent="Khoảng đang xem chưa có mốc phân tích khu vực.";return;
 }
 panel.hidden=false;
 frame.innerHTML=times.map(t=>`<option value="${t}">${full(t)}</option>`).join("");
 if(times.includes(previous))frame.value=previous;
 function draw(){
  const f=grid[frame.value],checks=f.checks;
  const yes=checks.filter(q=>q[1]===1),missing=checks.filter(q=>q[1]<0);
  status.textContent="IFS 0,25° · "+f.count+"/"+f.total+" điểm · "+yes.length+" tín hiệu · "+missing.length+" tiêu chí thiếu dữ liệu";
  const loc=pt=>pt[0]+"°B "+pt[1]+"°Đ";
  const group=(title,list)=>{
   const items=list.filter(q=>$("every").checked||q[1]===1);
   return '<div><h3>'+title+'</h3>'+(items.map(([name,state,why])=>
   '<details class="signal"><summary><span class="sc'+state+'">'+(state===1?"Có dấu hiệu":state===0?"Chưa đạt":"Thiếu dữ liệu")+'</span>'+esc(name)+'</summary><p>'+esc(why||"Thiếu trường khí tượng, điểm lưới hoặc mốc trước để so sánh.")+'</p></details>').join("")||"<p>Chưa có tín hiệu đủ điều kiện.</p>")+'</div>';
  };
  const site=data.sites[data.code],p=f.profile;
  const distance=pt=>Math.round(Math.hypot((pt[0]-site.lat)*111,(pt[1]-site.lon)*111*Math.cos(site.lat*Math.PI/180)));
  const nearest=yes.filter(q=>checks.indexOf(q)<f.split&&q[3].some(pt=>distance(pt)<=250));
  const prev=grid[new Date(Date.parse(frame.value+"Z")-21600000).toISOString().slice(0,16)];
  let trend="";
  if(prev){
   const gained=[],lost=[];
   checks.forEach(([name,state],i)=>{
    const before=prev.checks[i][1];
    if(state===1&&before===0)gained.push(name);
    if(state===0&&before===1)lost.push(name);
   });
   trend='<details class="synHelp"><summary>So với 6 giờ trước · '+gained.length+' mới đạt, '+lost.length+' không còn đạt</summary>'+
     '<p>Mới đạt tiêu chí · '+esc(gained.join(", ")||"Không có")+'</p><p>Không còn đạt · '+esc(lost.join(", ")||"Không có")+'</p><p>Chỉ so sánh tiêu chí đủ dữ liệu ở cả hai mốc. Thay đổi ngưỡng không xác nhận thời điểm bắt đầu hay kết thúc hình thế.</p></details>';
  }
  const profile=[925,850,700,500,200].map(l=>{
   const components=[];
   if(ok(p["d"+l])&&ok(p["s"+l]))components.push(fmt(p["d"+l])+"° / "+numVN(wind(3.6*p["s"+l]))+" "+wu());
   if(ok(p["t"+l]))components.push(numVN(p["t"+l])+"°C");
   if(ok(p["rh"+l]))components.push("RH "+fmt(p["rh"+l])+"%");
   if(ok(p["w"+l]))components.push("w "+numVN(p["w"+l],3)+" m/s");
   if(ok(p["z"+l]))components.push("Z "+fmt(p["z"+l])+" m");
   return '<div class="synrow"><b>'+l+' hPa</b><span>'+(components.join(" · ")||"—")+'</span></div>';
  }).join("");
  $("scanText").innerHTML='<p class="synreason">'+(nearest.length?"Tín hiệu có điểm lưới trong vòng 250 km quanh "+esc(site.name)+" gồm "+nearest.map(q=>esc(q[0])).join(", ")+".":"Chưa thấy tín hiệu vùng đạt tiêu chí trong vòng 250 km quanh "+esc(site.name)+".")+" Khoảng cách chỉ dùng để lọc vị trí.</p>";
  $("reports").innerHTML=trend+'<div class="synbody">'+group("Trên lưới khu vực",checks.slice(0,f.split))+group("Gần "+esc(site.name),checks.slice(f.split))+'</div>'+
   '<details class="synHelp"><summary>Gió và nhiệt ẩm · '+(f.atSite?"IFS tại sân bay":loc(f.point)+" · cách sân bay "+distance(f.point)+" km")+'</summary>'+profile+'</details>';
  const points=f.grid,min=Math.min(...points.map(t=>t[2])),max=Math.max(...points.map(t=>t[2]));
  const dot=([y,x,v,d,s],i)=>{
   const hue=25+(v-min)/Math.max(1,max-min)*186;
   const selected=y===f.point[0]&&x===f.point[1];
   return `<g data-i="${i}" transform="translate(${(x-90)*10+30},${(40-y)*10+18})"><circle r="8" fill="hsl(${hue} 72% 77%)" stroke="${selected?"#102f47":"#fff"}" stroke-width="${selected?2:0.5}"/>${ok(d)&&s>0?`<path transform="rotate(${d+180})" d="M0 6V-5M-3 -1L0 -5L3 -1" fill="none" stroke="#183e53" stroke-width="1.5"/>`:""}<title>${loc([y,x])} · ${v} hPa</title></g>`;
  };
  const axis=[0,10,20,30,40].map(k=>`<text x="0" y="${421-k*10}">${k}°</text><text x="${30+10*k}" y="442" text-anchor="middle">${90+k}°Đ</text>`).join("");
  $("field").innerHTML='<svg viewBox="0 0 454 450" aria-label="Điểm mẫu IFS theo vĩ độ Bắc, kinh độ Đông">'+axis+points.map(dot).join("")+'</svg><small>Áp suất quy về mực biển '+numVN(min)+" – "+numVN(max)+" hPa</small>";
  const read=([y,x,v,d,s])=>$("readGrid").textContent=loc([y,x])+" · "+numVN(v)+" hPa · Gió 850 hPa "+(ok(d)&&ok(s)?fmt(d)+"° / "+numVN(wind(s*3.6))+" "+wu():"—");
  const near=points.find(pt=>pt[0]===f.point[0]&&pt[1]===f.point[1]);
  if(near)read(near);else $("readGrid").textContent="Thiếu điểm gần sân bay.";
  $("field").onclick=e=>{const a=e.target.closest("g[data-i]");if(a)read(points[+a.dataset.i])};
 }
 frame.onchange=draw;$("every").onchange=draw;draw();
}
