"use strict";
function renderChart(){
 selectTabs("types",["Tầm nhìn","Mây","Gió","Mưa","Nhiệt ẩm"],type,i=>{type=i;renderChart()});
 const box=$("graph");
 box.readHour=null;
 if(!view.length){box.textContent="—";return}
 const groups=[
  [["v","Tầm nhìn","km",r=>ok(r.v)?r.v/1000:null,vis]],
  [["b","Chân mây",cu(),r=>r.b,r=>fmt(r.b)+" "+cu()],["top","Đỉnh mây",cu(),r=>ok(r.top)&&(!ok(r.b)||r.top>=r.b)?r.top:null,r=>fmt(r.top)+" "+cu()]],
  [["w","Gió",wu(),r=>r.w,r=>r.dir+" "+spd(r.w)+" "+wu()],["g","Giật",wu(),r=>r.g,r=>spd(r.g)+" "+wu()]],
  [["a","Mưa","mm",r=>r.a,r=>fmt(r.a,2)+" mm"],["ts","Dông","%",r=>r.ts,r=>fmt(r.ts)+"%"]],
  [["t","Nhiệt","°C",r=>r.t,r=>fmt(r.t,1)+"°C"],["td","Điểm sương","°C",r=>r.td,r=>fmt(r.td,1)+"°C"]]
 ];
 const group=groups[type],dual=group[1]?.[2]==="%",colors=["#007776","#b45217"];
 box.innerHTML='<div class="reading"><button id="prev" aria-label="Giờ trước">‹</button><div aria-live="polite" id="reading"></div><button id="next" aria-label="Giờ sau">›</button></div><svg id="svg" tabindex="0" role="slider" aria-label="Giờ dự báo"></svg><small id="note"></small>';
 const svg=$("svg"),width=svg.clientWidth;if(!width)return;
 const start=type===1?51:39,end=width-(dual?35:19),span=diff(view.at(-1).stamp,view[0].stamp),dx=(end-start)/Math.max(1,span+(type===3?1:0));
 const xs=view.map(r=>span?start+(diff(r.stamp,view[0].stamp)+(type===3?.5:0))*dx:(start+end)/2);
 const list=group.flatMap((g,i)=>dual&&i?[]:view.map(g[3])).filter(ok);
 const min=type===4?Math.floor(Math.min(...list)):0;
 const rawMax=Math.max(type===0?5:min+1,...list),power=10**Math.floor(Math.log10((rawMax-min)/4));
 const step=power*[1,2,2.5,5,10].find(k=>k*power>=(rawMax-min)/4);
 const high=min+4*step,y=(v,i=0)=>196-166*(i&&dual?v/100:(v-min)/(high-min));
 function add(tag,attrs,text="",root=svg){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  el.textContent=text;root.append(el);return el;
 }
 const line=(x1,y1,x2,y2,stroke,dash="",root=svg)=>add("line",{x1,y1,x2,y2,stroke,"stroke-dasharray":dash},"",root);
 add("text",{x:2,y:13},group[0][2]);
 if(dual)add("text",{x:width-22,y:13},"%");
 for(let j=0;j<=4;j++){
  const val=min+j*step,py=y(val);line(start,py,end,py,"#dfebef");
  add("text",{x:start-5,y:py+4,"text-anchor":"end"},+val.toFixed(2));
  if(dual)add("text",{x:end+5,y:py+4},25*j);
 }
 if(type===0)[1,3,5].forEach((v,i)=>line(start,y(v),end,y(v),["#c63250","#cb761e","#aa8d1a"][i],"5 4"));
 const ticks=Math.min(view.length,width<440?3:6);
 for(let j=0;j<ticks;j++){
  const i=Math.round(j*(view.length-1)/Math.max(1,ticks-1)),s=view[i].stamp;
  add("text",{x:Math.min(width-34,Math.max(xs[i],34)),y:218,"text-anchor":"middle"},span>=24?stamp(s).slice(0,2)+"h "+date(s):stamp(s));
 }
 group.forEach(([key,,,fn],i)=>{
  let path="",last=null;
  view.forEach((r,k)=>{
   const v=fn(r);if(!ok(v)){last=null;return}
   if(key==="a")add("rect",{x:xs[k]-dx*.36,y:y(v),width:Math.max(.7,dx*.72),height:196-y(v),fill:colors[i]});
   else{
    const joined=last&&diff(r.stamp,last.stamp)===1;
    path+=(joined?"L":"M")+xs[k]+","+y(v,i);
    if(!joined)add("circle",{cx:xs[k],cy:y(v,i),r:2,fill:colors[i]});
   }
   last=r;
  });
  add("path",{d:path,stroke:colors[i],fill:"none","stroke-width":2.2,"stroke-dasharray":i?"5 3":""});
 });
 const cursor=add("g",{"pointer-events":"none"});svg.setAttribute("aria-valuemin",0);svg.setAttribute("aria-valuemax",view.length-1);
 box.readHour=move;
 function move(n,preview=false){
  const at=Math.max(0,Math.min(view.length-1,n));
  if(!preview&&at!==index){index=at;showReading()}
  const r=view[at],x=xs[at];
  const tagX=Math.min(width-41,Math.max(41,x));
  $("prev").disabled=at===0;$("next").disabled=at===view.length-1;
  cursor.replaceChildren();line(x,22,x,199,"#10344b","3 3",cursor);
  add("rect",{x:tagX-39,y:0,width:78,height:20,rx:5,fill:"#10344b"},"",cursor);
  add("text",{x:tagX,y:14,"text-anchor":"middle",style:"fill:white;font-weight:600"},stamp(r.stamp)+" "+date(r.stamp),cursor);
  $("reading").innerHTML="<small>"+full(r.stamp)+" · "+r.kind+"</small>"+group.map((g,i)=>{
   const v=g[3](r);if(ok(v))add("circle",{cx:x,cy:y(v,i),r:4.5,fill:colors[i],stroke:"white","stroke-width":2},"",cursor);
   return `<b style="color:${colors[i]}">${g[1]} ${ok(v)?g[4](r):"—"}</b>`;
  }).join("");
  svg.setAttribute("aria-valuenow",at);svg.setAttribute("aria-valuetext",$("reading").innerText);
 }
 $("note").textContent=type===0?"Nét đứt ở 1, 3 và 5 km · Khoảng trống là dữ liệu thiếu":type===1?"Độ cao ước tính · Nét liền là chân mây, nét đứt là đỉnh mây. Khoảng trống là dữ liệu thiếu hoặc không hợp lệ.":dual?"Đường đứt dùng trục % bên phải":type===3?"":"";
 function track(e){
  const bounds=svg.getBoundingClientRect();
  if(!bounds.width)return;
  const px=(e.clientX-bounds.left)*width/bounds.width;
  let k=0;for(let i=1;i<xs.length;i++)if(Math.abs(xs[i]-px)<Math.abs(xs[k]-px))k=i;if(k!==index)move(k)}
 svg.onpointerdown=e=>{if(e.isPrimary&&e.button===0){track(e);svg.setPointerCapture(e.pointerId)}};
 svg.onpointermove=e=>{if(e.pointerType==="mouse"||e.pointerType==="pen"||svg.hasPointerCapture(e.pointerId))track(e)};
 svg.onkeydown=e=>{const k={ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:view.length-1}[e.key];if(k!==undefined){e.preventDefault();move(k)}};
 $("prev").onclick=()=>move(index-1);$("next").onclick=()=>move(index+1);move(index);
}
window.addEventListener("resize",()=>{if(data)renderChart()});
