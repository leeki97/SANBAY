"""Các tín hiệu hoàn lưu, dùng chung trường IFS cho mọi sân bay."""
import math
from statistics import mean
from datetime import datetime,timedelta
from . import synoptic as syn

WIDE={(y,x) for y in range(0,41,4) for x in range(90,131,4)}
INNER={(y,x) for y in range(6,27,2) for x in range(98,119,2)}
POINTS=sorted(WIDE|INNER)
FIELDS=dict(syn.FIELDS)
def decode(items, pts):
    if not isinstance(items,list) or len(items)!=len(pts):
        raise ValueError("Thiếu điểm")
    times={}
    for item,pt in zip(items,pts):
        if abs(item["latitude"]-pt[0])>.51 or abs(item["longitude"]-pt[1])>.51:
            raise ValueError("Sai vị trí")
        for stamp,p in syn.read_point(item).items():
            if stamp[11:] in ("00:00","06:00","12:00","18:00") and p.get("p") is not None:
                times.setdefault(stamp,{})[pt]=p
    if not times:
        raise ValueError("Thiếu mốc giờ")
    return times


def uv(p,l):
    s,d=p.get("s"+str(l)),p.get("d"+str(l))
    if None not in (s,d):
        return -s*math.sin(math.radians(d)),-s*math.cos(math.radians(d))


def cross(g,pt,step=2):
    y,x=pt
    return [g.get(k,{}) for k in [(y+step,x),(y-step,x),(y,x+step),(y,x-step)]]


def gradient(g,pt,l,step=2):
    vectors=[uv(p,l) for p in cross(g,pt,step)]
    if None in vectors:return {}
    (un,vn),(us,vs),(ue,ve),(uw,vw)=vectors
    dy=2*step*1.112
    dx=dy*math.cos(math.radians(pt[0]))
    return dict(div=(ue-uw)/dx+(vn-vs)/dy,rot=(ve-vw)/dx-(un-us)/dy)


def band(points):
    """Chuỗi liên thông có bề rộng kinh tuyến lớn nhất, không nối qua ô trống."""
    left=set(points)
    groups=[]
    while left:
        group={left.pop()}
        todo=list(group)
        while todo:
            y,x=todo.pop()
            for i in (-2,0,2):
                for j in (-2,0,2):
                    k=y+i,x+j
                    if k in left:
                        left.remove(k)
                        group.add(k)
                        todo.append(k)
        if len({x for y,x in group})>=4:groups.append(group)
    return max(groups,key=lambda b:len({x for y,x in b}),default=set())


def loc(k):
    return f"{k[0]}°B {k[1]}°Đ"


def span(b):
    ys,xs=zip(*b)
    lat=f"{min(ys)}–{max(ys)}" if min(ys)!=max(ys) else str(min(ys))
    return f"{lat}°B, {min(xs)}–{max(xs)}°Đ"


def region(g,old):
    checks=[]
    def result(name,available,positive,why,pts=()):
        checks.append([name,1 if available and positive else 0 if available else -1,why if available else "",sorted(pts) if available and positive else []])
    north=[k for k in WIDE if 28<=k[0]<=40 and 98<=k[1]<=126]
    def maximum(grid):
        good=[k for k in north if grid.get(k,{}).get("p") is not None and "t850" in grid[k]]
        return max(good,key=lambda k:grid[k]["p"]) if len(good)>=12 else None
    high,prev=maximum(g),maximum(old)
    highp=g[high]["p"] if high else 0
    cold=bool(high and highp>=1020 and g[high]["t850"]<=10)
    result("Áp cao lạnh lục địa",high,cold,
           f"Áp cao nhất vùng khảo sát phía Bắc {highp:.1f} hPa, nhiệt độ 850 hPa {g[high]['t850']:.1f}°C tại {loc(high)}." if high else "",[high])
    shift=high[1]-prev[1] if high and prev else 0
    result("Áp cao lạnh lệch Đông",high and prev,cold and prev and high[1]>=118 and (shift>=4 or prev[1]>=118),
           f"Cực đại mẫu ở {loc(high)}, thay đổi kinh độ {shift:+d}° sau 24 giờ. Có thể khác tâm thực." if high else "",[high])
    western=[k for k in INNER if 16<=k[0]<=24 and k[1]<=104 and "t850" in g.get(k,{})]
    east=[g[k]["p"] for k in INNER if 16<=k[0]<=24 and 108<=k[1]<=112 and k in g]
    warm=[k for k in western if g[k]["t850"]>=24 and g[k]["t2"]>=32 and east and g[k]["p"]<=mean(east)-2] if all("t2" in g[k] for k in western) else []
    result("Áp thấp nóng phía Tây",len(western)>=6 and len(east)>=6 and all("t2" in g[k] for k in western),len(warm)>=2,
           f"{len(warm)} điểm phía Tây có nhiệt 850 ≥24°C, sát đất ≥32°C và áp thấp hơn phía Đông ít nhất 2 hPa.",warm)
    tests={k:[] for k in ("front","trough","squeeze","itcz","east","tropical","ridge","west","sub","jet","div","tr700")}
    valid={k:0 for k in tests}
    def add(name,condition):
        valid[name]+=1
        if condition:tests[name].append(pt)
    for pt in sorted(INNER & g.keys()):
        y,x=pt
        a=g[pt]
        n,s,e,w=cross(g,pt)
        if all(p.get("p") is not None for p in (n,s)):
            trough=min(n["p"],s["p"])-a["p"]>=.5
            add("trough",trough)
            pn,ps,_,_=cross(old,pt)
            if pn and ps and pt in old:
                rise=n["p"]-pn["p"]
                add("squeeze",trough and rise>=2 and rise-(a["p"]-old[pt]["p"])>=1.5 and n["p"]-a["p"]>=2)
            if "t850" in n and "t850" in s and uv(n,925) and uv(s,925):
                add("front",s["t850"]-n["t850"]>=4 and uv(n,925)[1]<=-2 and uv(s,925)[1]-uv(n,925)[1]>=5 and n["p"]-a["p"]>=1)
        vg=gradient(g,pt,850)
        if vg and y<=20 and "rh700" in a and "rain" in a and "w700" in a:
            add("itcz",vg["div"]<=-.8 and uv(n,850)[1]<0<uv(s,850)[1] and a["rh700"]>=70 and a["rain"]>=.1 and a["w700"]>.03)
        if vg and uv(a,850) and "rh700" in a:
            add("east",uv(a,850)[0]<=-3 and vg["rot"]>=1 and vg["div"]<=-.3 and a["rh700"]>=65)
        if 6<=y<=24 and all(uv(p,10) and "p" in p for p in (n,s,e,w)) and vg and "rain" in a:
            ring=[uv(n,10)[0],-uv(s,10)[0],-uv(e,10)[1],uv(w,10)[1]]
            add("tropical",a["p"]<=1008 and min(p["p"] for p in (n,s,e,w))>=a["p"]+1 and max(ring)<0 and vg["rot"]>=1 and a["rain"]>=.1)
        for l,key in ((500,"west"),(700,"tr700")):
            z=f"z{l}"
            if all(z in p for p in (a,e,w)) and uv(a,l):
                gap=a[z]-(e[z]+w[z])/2
                add(key,gap<=-6 and a[z]<min(e[z],w[z]) and (l==700 or uv(a,l)[0]>0))
                if l==500:add("ridge",gap>=6 and a[z]>max(e[z],w[z]))
        if x>=108 and y>=14 and "z500" in a and gradient(g,pt,500):
            add("sub",a["z500"]>=5880 and gradient(g,pt,500)["rot"]<-.3)
        if gradient(g,pt,200):add("div",gradient(g,pt,200)["div"]>=1)
    for pt in sorted(WIDE & g.keys()):
        if "s200" in g[pt]:add("jet",g[pt]["s200"]>=30)
    for key,name,criterion in [
        ("front","Vùng chuyển tiếp kiểu front lạnh","Nhiệt 850 giảm ≥4°C về phía Bắc, gió 925 đổi thành phần kinh hướng ≥5 m/s, áp phía Bắc cao hơn."),
        ("trough","Rãnh áp thấp mặt đất","Áp thấp hơn hai phía Bắc và Nam ≥0,5 hPa."),
        ("squeeze","Rãnh áp thấp bị nén","Áp phía Bắc tăng ≥2 hPa/24 giờ và nhanh hơn trục rãnh ≥1,5 hPa."),
        ("itcz","Dải hội tụ nhiệt đới nghi vấn","Hội tụ 850, gió hai phía hướng vào dải, ẩm và nâng ở 700 hPa kèm mưa."),
        ("east","Nhiễu động gió Đông","Gió Đông 850 kèm xoáy thuận, hội tụ và tầng giữa ẩm."),
        ("tropical","Xoáy thấp cần đối chiếu bản tin bão / ATNĐ","Cực tiểu áp, gió xoáy thuận bốn phía và có mưa. Không xác định cấp bão."),
        ("tr700","Rãnh thấp 700 hPa","Độ cao mặt 700 thấp hơn lân cận Đông–Tây."),
        ("west","Rãnh gió Tây 500 hPa","Độ cao mặt 500 thấp hơn lân cận trong dòng hướng về Đông."),
        ("ridge","Sống cao 500 hPa","Độ cao mặt 500 cao hơn lân cận Đông–Tây."),
        ("sub","Rìa áp cao cận nhiệt đới","Độ cao 500 hPa ≥5.880 m kèm xoáy nghịch phía Đông."),
        ("jet","Dải gió mạnh 200 hPa · dấu hiệu dòng xiết","Có gió ≥30 m/s ở các điểm lân cận trên lưới rộng."),
        ("div","Phân kỳ 200 hPa","Phân kỳ ngang ≥1 × 10⁻⁵ s⁻¹.")]:
        pts=tests[key]
        if key in ("front","trough","squeeze","itcz"):
            pts=band(pts)
            criterion+=" Cần dải liên tục qua ít nhất 4 kinh tuyến."
        elif key=="jet":
            pts=connected(pts,4)
        elif key!="tropical":
            pts=connected(pts)
        positive=len(pts)>=(1 if key=="tropical" else 3)
        result(name,valid[key]>= (40 if key=="jet" else 8),positive,
               (span(pts)+". " if positive else "")+criterion,pts)
    return checks


def connected(points,step=2):
    pts=set(points)
    return [k for k in sorted(pts) if any((k[0]+a,k[1]+b) in pts for a,b in ((step,0),(-step,0),(0,step),(0,-step)))]


def local_checks(g,old,prior,site,checks,local=None,local_old=None,*,five=False):
    y,x=site["lat"],site["lon"]
    k=(y,x) if five else min(sorted(INNER),key=lambda p:(p[0]-y)**2+((p[1]-x)*math.cos(math.radians(y)))**2)
    a,b=g.get(k,{}),old.get(k,{})
    if local is not None:
        a=local
        b=local_old or {}
    def add(name,avail,test,text):
        if not avail:
            issues=[]
            level=next((l for l in (925,850,700,200) if str(l) in name),None)
            if level and name.startswith(("Hội tụ","Phân kỳ","Bình lưu")):
                for direction,pt in zip(("Bắc","Nam","Đông","Tây"),cross(g,k)):
                    if not pt:
                        issues.append("thiếu điểm phía "+direction)
                    elif pt.get("ps") is not None and pt["ps"]<=level:
                        issues.append(f"phía {direction} có áp suất bề mặt {pt['ps']:.0f} hPa, mực {level} hPa nằm dưới hoặc sát địa hình")
            if level and a.get("ps") is not None and a["ps"]<=level:
                issues.append(f"áp suất bề mặt {a['ps']:.0f} hPa không cho phép dùng mực {level} hPa")
            if name.startswith("Gió mùa"):
                issues.append("cần 4 mốc liên tiếp, mỗi mốc có ít nhất 5 điểm lân cận và 12 điểm đầu nguồn")
            text="Chưa thể tính vì "+", ".join(issues)+"." if issues else "Chưa đủ trường đầu vào hoặc mốc so sánh."
        checks.append([name,1 if avail and test else 0 if avail else -1,text,[k] if avail and test else []])
    if not five:
        ok=all(key in a for key in ("t850","d850","s850","p")) and all(key in b for key in ("t850","p"))
        dp=a["p"]-b["p"] if ok else 0
        dt=a["t850"]-b["t850"] if ok else 0
        ne=ok and (a["d850"]>=330 or a["d850"]<=75) and a["s850"]>=3
        change=f"Biến áp {dp:+.1f} hPa, nhiệt 850 thay đổi {dt:+.1f}°C trong 24 giờ."
        add("Không khí lạnh tăng cường",ok and checks[0][1]>=0,ne and dp>=1.5 and dt<=-1.5 and checks[0][1]==1,change+" Cần gió Bắc–Đông Bắc và áp cao lạnh phía Bắc.")
        add("Áp cao lạnh suy yếu tại khu vực",ok and checks[0][1]>=0,checks[0][1]==1 and dp<=-1.5 and dt>=1,change+" Áp giảm, nhiệt tăng dưới ảnh hưởng khả dĩ của áp cao phía Bắc.")
        neigh=[k2 for k2 in INNER if abs(k2[0]-k[0])<=2 and abs(k2[1]-k[1])<=2]
        for name,lo,hi in (("Gió mùa Đông Bắc",15,85),("Gió mùa Tây Nam",190,265)):
            hits=[]
            upstream=[j for j in INNER if (8<=j[0]<=16 and 98<=j[1]<=106 if lo==190 else 16<=j[0]<=24 and 108<=j[1]<=118)]
            for frame in prior:
                points=[frame[p] for p in neigh if uv(frame.get(p,{}),850)]
                remote=[frame[p] for p in upstream if uv(frame.get(p,{}),850) and "rh850" in frame[p]]
                if len(points)>=5 and len(remote)>=12:
                    fraction=sum(lo<=p["d850"]<=hi and p["s850"]>=4 and (lo!=190 or p["rh850"]>=65) for p in remote)/len(remote)
                    hits.append(min(fraction,sum(lo<=p["d850"]<=hi and p["s850"]>=4 for p in points)/len(points)))
            add(name,len(hits)==4,len(hits)==4 and min(hits)>=.55,
                f"Tỷ lệ thấp hơn giữa nhóm gần và nhóm đầu nguồn có hướng {lo}–{hi}° và tốc độ ≥4 m/s ở 850 hPa qua 4 mốc liên tiếp là "+", ".join(f"{h:.0%}" for h in hits)+". Luồng Tây Nam cần thêm RH 850 ≥65% ở đầu nguồn. Chỉ là tín hiệu hoàn lưu.")
    def has(*keys):return all(i in a for i in keys)
    add("Gió Đông Nam ẩm 925 hPa",has("d925","s925","rh925"),has("d925","s925","rh925") and 95<=a["d925"]<=165 and a["s925"]>=2 and a["rh925"]>=80,
        "Gió 95–165°, tốc độ ≥2 m/s, RH ≥80%.")
    for name,l,u in (("Nghịch nhiệt giữa 2 m và 925 hPa","t2","t925"),("Nghịch nhiệt giữa 925 và 850 hPa","t925","t850")):
        delta=a[u]-a[l] if has(l,u) else 0
        add(name,has(l,u),delta>=.5,f"Nhiệt trên trừ dưới {delta:+.1f}°C. Không xác định độ dày lớp nghịch nhiệt.")
    if uv(a,850):
        n,s,e,w=cross(g,k)
        u,v=uv(a,850)
        for key,label,unit,floor in [("t850","Bình lưu nhiệt 850 hPa","°C",1),("rh850","Bình lưu độ ẩm tương đối 850 hPa","điểm %",5)]:
            ready=all(key in p for p in (n,s,e,w))
            adv=-21600*(u*(e[key]-w[key])/math.cos(math.radians(k[0]))+v*(n[key]-s[key]))/444800 if ready else 0
            add(label,ready,abs(adv)>=floor,f"Thành phần do gió vận chuyển {adv:+.1f} {unit}/6 giờ nếu giữ nguyên trường gió và gradient.")
    else:
        for name in ("Bình lưu nhiệt 850 hPa","Bình lưu độ ẩm tương đối 850 hPa"):add(name,False,False,"")
    n,s,e,w=cross(g,k)
    ready=uv(a,925) is not None and all("rh925" in p for p in (n,s,e,w))
    transport=0
    if ready:
        u,v=uv(a,925)
        transport=-21600*(u*(e["rh925"]-w["rh925"])/math.cos(math.radians(k[0]))+v*(n["rh925"]-s["rh925"]))/444800
    add("Bình lưu ẩm tương đối 925 hPa",ready,transport>=5,f"Thành phần vận chuyển RH {transport:+.1f} điểm %/6 giờ. Không phải thông lượng hơi nước.")
    for level in [850,700,200]:
        grad=gradient(g,k,level)
        div=grad.get("div",0)
        label=("Phân kỳ" if level==200 else "Hội tụ") +f" gần sân bay ở {level} hPa"
        add(label,bool(grad),div>=.5 if level==200 else div<=-.5,f"Phân kỳ ngang {div:+.2f} × 10⁻⁵ s⁻¹. Dấu âm là hội tụ.")
    add("Dòng lên ẩm 700 hPa",has("w700","rh700"),has("w700","rh700") and a["w700"]>=.03 and a["rh700"]>=70,"Vận tốc đứng ≥0,03 m/s, RH ≥70%.")
    add("Chuyển động giáng 700 hPa",has("w700"),has("w700") and a["w700"]<=-.03,"Vận tốc đứng ≤−0,03 m/s.")
    add("Ẩm tầng thấp, khô tầng giữa",has("rh850","rh700"),has("rh850","rh700") and a["rh850"]>=80 and a["rh700"]<60,"RH 850 ≥80%, RH 700 <60%.")
    add("Lớp ẩm 850–700 hPa",has("rh850","rh700"),has("rh850","rh700") and a["rh850"]>=80 and a["rh700"]>=70,"RH 850 ≥80%, RH 700 ≥70%.")
    return k,a


def diagnose(frames,site,profile=None):
    def before(t,h):
        return frames.get((datetime.fromisoformat(t)-timedelta(hours=h)).isoformat(timespec="minutes"),{})
    output={}
    for t,g in sorted(frames.items()):
        old=before(t,24)
        checks=region(g,old)
        n=len(checks)
        local=(profile or {}).get(t)
        past=(profile or {}).get((datetime.fromisoformat(t)-timedelta(days=1)).isoformat(timespec="minutes"))
        k,a=local_checks(g,old,[before(t,h) for h in (18,12,6,0)],site,checks,local,past)
        output[t]=dict(checks=checks,split=n,point=k,profile=a,atSite=local is not None,count=len(g),total=len(POINTS),
            grid=[[y,x,p["p"],p.get("d850"),p.get("s850")] for (y,x),p in g.items()])
    return output

def five_point_report(profile,items,lat,lon):
    # Tính tại tọa độ yêu cầu, không dịch sang điểm của lưới rộng.
    center=lat,lon
    coords=[center,(lat+2,lon),(lat-2,lon),(lat,lon+2),(lat,lon-2)]
    points=[profile]+[syn.read_point(item) for item in items[1:]]
    output={}
    for stamp,a in profile.items():
        if stamp[11:] not in ("00:00","06:00","12:00","18:00"):
            continue
        g={k:r[stamp] for k,r in zip(coords,points) if stamp in r and r[stamp].get("p") is not None}
        old=profile.get((datetime.fromisoformat(stamp)-timedelta(days=1)).isoformat(timespec="minutes"),{})
        checks=[]
        if all(p.get("p") is not None and "t850" in p for p in (a,old)):
            dp=a["p"]-old["p"]
            dt=a["t850"]-old["t850"]
            for sign,label in ((1,"Áp tăng, tầng 850 lạnh đi"),(-1,"Áp giảm, tầng 850 ấm lên")):
                checks.append([label,int(dp*sign>=1.5 and dt*sign<=-1.5),f"Trong 24 giờ, áp thay đổi {dp:+.1f} hPa và nhiệt 850 hPa thay đổi {dt:+.1f}°C.",[]])
        else:
            for label in ("Áp tăng, tầng 850 lạnh đi","Áp giảm, tầng 850 ấm lên"):
                checks.append([label,-1,"Thiếu áp suất hoặc nhiệt 850 hPa cùng giờ hôm trước.",[]])
        for key,label,limit,desc in (("ns","Áp phía Bắc cao hơn phía Nam",2,"Chênh áp Bắc trừ Nam"),
                                    ("ew","Áp phía Đông cao hơn phía Tây",2,"Chênh áp Đông trừ Tây"),
                                    ("s200","Gió mạnh 200 hPa",30,"Tốc độ gió tại điểm sân bay")):
            v=a.get(key)
            unit="m/s" if key=="s200" else "hPa"
            checks.append([label,int(v>=limit) if v is not None else -1,
                           f"{desc} {v:.1f} {unit}. Ngưỡng {limit} {unit}." if v is not None else "Thiếu dữ liệu cùng giờ.",[]])
        n=len(checks)
        local_checks(g,{},{},dict(lat=lat,lon=lon),checks,a,old,five=True)
        output[stamp]=dict(checks=checks,split=n,point=center,profile=a,atSite=True,count=len(g),total=5,
                           grid=[[y,x,p["p"],p.get("d850"),p.get("s850")] for (y,x),p in g.items()])
    return output
