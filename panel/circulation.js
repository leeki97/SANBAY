"use strict";
function renderGrid(){
 const grid=data.circulation,status=$("scanStatus"),panel=$("gridPanel");
 $("regionalPanel").hidden=!grid;
 if(!grid)return;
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
  const yes=checks.filter(q=>q[1]===1),missing=checks.filter(q=>q[1]===-1),terrain=checks.filter(q=>q[1]===-2);
  status.textContent="IFS 0,25° · "+f.count+"/"+f.total+" điểm · "+yes.length+" tín hiệu"+
    (terrain.length?" · "+terrain.length+" tiêu chí bị giới hạn do địa hình":"")+
    (missing.length?" · "+missing.length+" tiêu chí thiếu dữ liệu":"");
  const loc=pt=>pt[0]+"°B "+pt[1]+"°Đ";
  const group=(title,list)=>{
   const items=list.filter(q=>$("every").checked||q[1]===1);
   return '<div><h3>'+title+'</h3>'+(items.map(([name,state,why])=>
   '<details class="signal"><summary><span class="sc'+state+'">'+(state===1?"Có dấu hiệu":state===0?"Chưa đạt":state===-2?"Địa hình":"Thiếu dữ liệu")+'</span>'+esc(name)+'</summary><p>'+esc(why||"Thiếu trường khí tượng, điểm lưới hoặc mốc trước để so sánh.")+'</p></details>').join("")||"<p>Chưa có tín hiệu đủ điều kiện.</p>")+'</div>';
  };
  const site=data.sites[data.code],p=f.profile;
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
  const bounds=f.corners;
  const region=bounds[0][0]+"–"+bounds[3][0]+"°B, "+bounds[0][1]+"–"+bounds[3][1]+"°Đ";
  $("scanText").textContent="Ô chứa "+site.name+" · "+region+". Lưới dùng chung cho 22 sân bay.";
  if(f.blocked?.length)$("scanText").textContent+=" Địa hình hạn chế số liệu tầng thấp tại "+f.blocked.join(", ")+".";
  const local=view.find(r=>r.stamp===frame.value);
  const triangle=ok(p.triangle925)?'<p><b>Bình lưu RH 925 hPa trên 3 góc</b> · '+(p.triangle925>0?"+":"")+numVN(p.triangle925,2)+' điểm %/6 giờ. Ước tính cho tam giác còn dữ liệu, không tính vào tín hiệu toàn ô.</p>':"";
  const upper=ok(p.rh850)||ok(p.s850)?'<p><b>Ô lưới ở 850 hPa</b> · '+[ok(p.rh850)?"RH "+fmt(p.rh850)+"%":"",ok(p.s850)?fmt(p.d850)+"° / "+numVN(wind(3.6*p.s850))+" "+wu():""].filter(Boolean).join(" · ")+"</p>":"";
  const surface=local?'<p><b>Dự báo tại '+esc(site.name)+'</b> · RH 2 m '+fmt(local.rh)+'% · T − Td '+numVN(local.spread)+' °C · Gió 10 m '+esc(local.dir)+' / '+spd(local.w)+' '+wu()+'</p>':"";
  const slot=view.filter(r=>diff(r.stamp,frame.value)>=0&&diff(r.stamp,frame.value)<6);
  const summary=synStats(slot);
  const diagnosis='<div class="slotSummary"><b>'+synRange(slot)+' ngày '+date(frame.value)+' · '+summary.title+'</b><p>'+interpretation(slot,summary)+'</p><p>'+synImpact(slot)+'</p></div>';
  const context='<div class="localProfile">'+surface+upper+triangle+'</div>';
  $("reports").innerHTML=diagnosis+context+trend+'<div class="synbody">'+group("Toàn lưới",checks.slice(0,f.split))+group("Ô chứa sân bay",checks.slice(f.split))+'</div>'+
    '<details class="synHelp"><summary>Gió và nhiệt ẩm trung bình · '+region+'</summary>'+profile+'</details>';
  const ys=[26,21,16,11,6],xs=[96,101,106,111,116];
  const matrixEl=$("field");
  matrixEl.innerHTML='<div class="matrix"><small>°B/°Đ</small>'+xs.map(x=>"<small>"+x+"°</small>").join("")+
   ys.map(y=>"<small>"+y+"°</small>"+xs.map(x=>{
    const i=f.grid.findIndex(p=>p[0]===y&&p[1]===x);
    if(i<0)return "<span>—</span>";
    const focus=bounds.some(pt=>pt[0]===y&&pt[1]===x);
    return `<button data-idx="${i}" class="${focus?"near":""}" aria-label="${loc([y,x])}">${numVN(f.grid[i][2],0)}</button>`;
   }).join("")).join("")+"</div>";
  const select=btn=>{
   if(!btn)return;
   matrixEl.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b===btn));
   const [y,x,p,d,s]=f.grid[+btn.dataset.idx];
   $("readGrid").textContent=loc([y,x])+" · "+numVN(p)+" hPa · Gió 850 hPa "+(ok(d)&&ok(s)?fmt(d)+"° / "+numVN(wind(s*3.6))+" "+wu():"—");
  };
  matrixEl.onpointerover=e=>{if(e.pointerType==="mouse")select(e.target.closest("button"))};
  matrixEl.onfocusin=matrixEl.onclick=e=>select(e.target.closest("button"));
  select(matrixEl.querySelector(".near")||matrixEl.querySelector("button"));
 }
 frame.onchange=draw;$("every").onchange=draw;draw();
}
