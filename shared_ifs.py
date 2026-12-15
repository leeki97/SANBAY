"""Một trường IFS 5×5 cho mọi sân bay, không thay thế số liệu tại trạm."""
from datetime import datetime,timedelta
from statistics import mean
import math
import streamlit as st
from airports import OPEN_METEO_URL,TIMEZONE,FORECAST_DAYS
from meteo_limit import gate
import synoptic
from circulation import uv

YS=(6,11,16,21,26)
XS=(96,101,106,111,116)
POINTS=[(y,x) for y in YS for x in XS]
FIELDS=[k for k in synoptic.FIELDS if k not in ("wind_speed_10m","wind_direction_10m","precipitation","geopotential_height_700hPa")]


def params():
    return dict(latitude=",".join(str(y) for y,x in POINTS),
                longitude=",".join(str(x) for y,x in POINTS),
                hourly=",".join(FIELDS),wind_speed_unit="ms",models="ecmwf_ifs025",
                timezone=TIMEZONE,forecast_days=FORECAST_DAYS,past_days=1,cell_selection="nearest")


def decode(items):
    if not isinstance(items,list) or len(items)!=len(POINTS):
        raise ValueError("Sai số điểm IFS")
    frames={}
    for pos,item in zip(POINTS,items):
        if abs(item["latitude"]-pos[0])>.5 or abs(item["longitude"]-pos[1])>.5:
            raise ValueError("Sai tọa độ IFS")
        for t,p in synoptic.read_point(item).items():
            if p.get("p") is not None:
                frames.setdefault(t,{})[pos]=p
    if not frames:raise ValueError("Thiếu dữ liệu IFS")
    return frames


@st.cache_data(ttl=43200,max_entries=2,show_spinner=False)
def shared_grid(cycle):
    response=gate.get(OPEN_METEO_URL,params=params(),timeout=(5,30))
    response.raise_for_status()
    return decode(response.json())


def box(lat,lon):
    if not YS[0]<=lat<=YS[-1] or not XS[0]<=lon<=XS[-1]:
        raise ValueError("Ngoài miền lưới")
    y=max(a for a in YS[:-1] if a<=lat)
    x=max(a for a in XS[:-1] if a<=lon)
    return [(y,x),(y,x+5),(y+5,x),(y+5,x+5)]


def cell_profile(frame,corners):
    # Thứ tự Tây Nam, Đông Nam, Tây Bắc, Đông Bắc. Chỉ tính khi đủ bốn góc.
    pts=[frame.get(k,{}) for k in corners]
    fields=set.intersection(*(set(p) for p in pts))
    profile={k:mean(p[k] for p in pts) for k in fields
             if not k.startswith("d") and all(p[k] is not None for p in pts)}
    lat=corners[0][0]+2.5
    dx=5*111200*math.cos(math.radians(lat))
    dy=5*111200
    def diff(values):
        sw,se,nw,ne=values
        return ((se+ne-sw-nw)/2,(nw+ne-sw-se)/2)
    if 'p' in profile:
        profile["ew"],profile["ns"]=diff([p["p"] for p in pts])
    for level in (925,850,700,500,200):
        vectors=[uv(p,level) for p in pts]
        if None in vectors:continue
        us,vs=zip(*vectors)
        u,v=mean(us),mean(vs)
        # Keep scalar mean for display, require directional agreement for inference.
        profile[f"coherence{level}"]=math.hypot(u,v)/max(profile[f"s{level}"],1e-6)
        if math.hypot(u,v)>.2:
            profile[f"d{level}"]=math.degrees(math.atan2(-u,-v))%360
        div=diff(us)[0]/dx+diff(vs)[1]/dy
        profile[f"div{level}"]=div*1e5
        if level==700:profile["conv"]=-div*1e5
        if level in (925,850):
            for key in (f"t{level}",f"rh{level}"):
                if key in profile:
                    de,dn=diff([p[key] for p in pts])
                    profile["adv"+key]=-21600*(u*de/dx+v*dn/dy)
    # One terrain-masked corner leaves a right triangle. Only use the
    # two observed edges. Never extrapolate the missing corner or the site.
    terrain = [i for i,p in enumerate(pts) if p.get("ps") is not None and p["ps"]<=925]
    if len(terrain)==1:
        valid = [i for i in range(4) if i not in terrain]
        if all((pts[i].get("ps") or 0)>925 and pts[i].get("rh925") is not None
               and uv(pts[i],925) is not None for i in valid):
            origin=3-terrain[0]
            east,west = origin|1,origin&2
            north,south = origin|2,origin&1
            east_grad=(pts[east]["rh925"]-pts[west]["rh925"])/dx
            north_grad=(pts[north]["rh925"]-pts[south]["rh925"])/dy
            u,v=map(mean,zip(*(uv(pts[i],925) for i in valid)))
            profile["triangle925"]=-21600*(u*east_grad+v*north_grad)
    return profile


def tests(a,b,frame):
    checks=[]
    def check(label,val,threshold,unit="",sign=1):
        if val is None:
            checks.append([label,-1,"Thiếu mốc so sánh hoặc một trong bốn góc ô lưới thiếu số liệu hợp lệ ở tầng này.",[]])
            return
        flag=int(sign*val>=threshold)
        op="≥" if sign==1 else "≤"
        checks.append([label,flag,f"{val:.2f} {unit} · Điều kiện {op} {sign*threshold:g} {unit}.",[]])
    # Tín hiệu trên các hàng và cột của toàn lưới, tách biệt với ô chứa sân bay.
    north=[frame.get((26,x),{}).get('p') for x in XS]
    south=[frame.get((16,x),{}).get('p') for x in XS]
    check("Áp suất trung bình 26°B cao hơn 16°B",None if None in north+south else mean(north)-mean(south),3,"hPa")
    trough=[]
    for y in YS[1:-1]:
        contrasts=[]
        for x in XS:
            values=[frame.get((j,x),{}).get('p') for j in (y-5,y,y+5)]
            if None not in values:contrasts.append(min(values[0],values[2])-values[1])
        if len(contrasts)==5:
            trough.append((max(min(contrasts[i:i+3]) for i in range(3)),y))
    val,y=max(trough,default=(None,None))
    check("Dải áp tương đối thấp theo vĩ tuyến",val,.5,"hPa")
    if y:checks[-1][2]+=f" Xét ba kinh tuyến liền nhau, so hàng {y}°B với hai hàng kề."
    for sign,title in ((1,"Dấu hiệu sống cao 500 hPa"),(-1,"Dấu hiệu rãnh thấp 500 hPa")):
        values=[]
        for x in XS[1:-1]:
            for y in YS:
                z=[frame.get((y,j),{}).get("z500") for j in (x-5,x,x+5)]
                if None not in z:values.append((min(sign*(z[1]-z[0]),sign*(z[1]-z[2])),y,x))
        val,y,x=max(values,default=(None,None,None))
        check(title,val,10,"m")
        if y:checks[-1][2]+=f" Điểm {y}°B {x}°Đ so với hai điểm Đông và Tây."
    fast=[p["s200"] for p in frame.values() if "s200" in p]
    check("Gió mạnh 200 hPa trên lưới",max(fast) if len(fast)>=20 else None,30,"m/s")
    split=len(checks)
    for key,title,limit,unit,sign in [
        ("ns","Áp phía Bắc cao hơn phía Nam",2,"hPa",1),("ew","Áp phía Đông cao hơn phía Tây",2,"hPa",1),
        ("div850","Hội tụ 850 hPa",.5,"× 10⁻⁵ s⁻¹",-1),("div700","Hội tụ 700 hPa",.5,"× 10⁻⁵ s⁻¹",-1),
        ("div200","Phân kỳ 200 hPa",.5,"× 10⁻⁵ s⁻¹",1),("w700","Chuyển động thăng 700 hPa",.03,"m/s",1),
        ("w700","Chuyển động giáng 700 hPa",.03,"m/s",-1),("advrh925","Bình lưu ẩm tương đối 925 hPa",5,"điểm %/6 giờ",1),
        ("advrh850","Bình lưu ẩm tương đối 850 hPa",5,"điểm %/6 giờ",1),("advt850","Bình lưu nóng 850 hPa",1,"°C/6 giờ",1),
        ("advt850","Bình lưu lạnh 850 hPa",1,"°C/6 giờ",-1)]:
        check(title,a.get(key),limit,unit,sign)
    for upper,lower,title in [("t925","t2","Nghịch nhiệt từ 2 m đến 925 hPa"),("t850","t925","Nghịch nhiệt từ 925 đến 850 hPa")]:
        check(title,a[upper]-a[lower] if upper in a and lower in a else None,.5,"°C")
    def condition(title,ready,flag,why):
        checks.append([title,int(flag) if ready else -1,why if ready else "Thiếu trường đầu vào hoặc mốc cùng giờ hôm trước.",[]])
    ready=all(k in a and k in b for k in ("t850","p"))
    dp=a["p"]-b["p"] if ready else 0
    dt=a["t850"]-b["t850"] if ready else 0
    for sign,title in [(1,"Áp tăng, tầng 850 lạnh đi"),(-1,"Áp giảm, tầng 850 ấm lên")]:
        condition(title,ready,sign*dp>=1.5 and sign*dt<=-1.5,f"24 giờ · Áp {dp:+.1f} hPa, nhiệt 850 hPa {dt:+.1f}°C.")
    condition("Gió Đông Nam ẩm 925 hPa",all(k in a for k in ("d925","s925","rh925")),
              95<=a.get("d925",0)<=165 and a.get("s925",0)>=2 and a.get("rh925",0)>=80,"Gió 95–165°, tốc độ ≥2 m/s, RH ≥80%.")
    for label,moist in (("Ẩm thấp, khô tầng giữa",False),("Lớp ẩm 850–700 hPa",True)):
        condition(label,"rh850" in a and "rh700" in a,a.get("rh850",0)>=80 and
                  (a.get("rh700",0)>=70 if moist else a.get("rh700",0)<60),"RH 850 ≥80%, RH 700 "+("≥70%." if moist else "<60%."))
    return split,checks


def spatial_signals(frame, previous, corners, lat, lon):
    """Spatial evidence only. Values are missing if required neighbours are absent."""
    s,w=corners[0]
    out={}

    def value(grid,y,x,key="p"):
        return grid.get((y,x),{}).get(key)

    # A reproducible neighbourhood of the airport, not a scan of distant systems.
    # The four wind projections are positive for anticlockwise flow.
    for y,x in corners:
        ring=[(y,x+5),(y+5,x),(y,x-5),(y-5,x)]
        centre=value(frame,y,x)
        around=[value(frame,*pt) for pt in ring]
        if centre is None or None in around:
            continue
        vectors=[uv(frame[k],850) for k in ring]
        if None in vectors:
            continue
        east,north,west,south=vectors
        tangents=(east[1],-north[0],-west[1],south[0])
        for sign,key in ((1,"cyclone"),(-1,"anticyclone")):
            depth=min(sign*(a-centre) for a in around)
            if depth>0 and min(sign*v for v in tangents)>=1 and depth>out.get(key,0):
                out[key]=depth
                out[key+"At"]=[y,x]

    # Require a coherent 850-hPa current across two latitude bands.
    near_x=min(XS,key=lambda k:abs(k-lon))
    cols=sorted(sorted(XS,key=lambda k:abs(k-near_x))[:3])
    rows=[[frame.get((y,x),{}) for x in cols] for y in (s,s+5)]
    for key,start,end in (("swArea",195,265),("neArea",0,80),("eastArea",65,115)):
        counts=[sum(p.get("s850",0)>=3 and start<=p.get("d850",-1)<=end for p in row) for row in rows]
        if all(all(p.get("d850") is not None and p.get("s850") is not None for p in row) for row in rows):
            out[key]=min(counts)
    # Opposing meridional winds along a zonal band, southwesterly south of it.
    vectors=[[uv(p,850) for p in row] for row in rows]
    if all(v is not None for row in vectors for v in row):
        out["confluent"]=sum(a[1]>=1 and b[1]<=-1 for a,b in zip(*vectors))
        out["monsoonShear"]=sum(a[0]>=2 and a[1]>=1 and b[0]<=-2 and b[1]<=-1 for a,b in zip(*vectors))
    # Eastward rise on both rows; by itself insufficient to name a subtropical high.
    east_heights=[[value(frame,y,x,"z500") for x in (w,w+5,w+10)] for y in (s,s+5)]
    if all(None not in row for row in east_heights):
        out["riseEast500"]=min(min(b-a,c-b) for a,b,c in east_heights)

    # Check the eastern ridge against the wind field, not just a height threshold.
    # Clockwise rotation in the Northern Hemisphere on a four-point ring.
    for y in (s,s+5):
        x=w+5
        ring=[(y,x+5),(y+5,x),(y,x-5),(y-5,x)]
        centre=value(frame,y,x,"z500")
        heights=[value(frame,*k,"z500") for k in ring]
        winds=[uv(frame.get(k,{}),500) for k in ring]
        if centre is None or None in heights or None in winds:
            continue
        east,north,west,south=winds
        if min(-east[1],north[0],west[1],-south[0])>=1 and centre-max(heights)>=10:
            out["high500"]=max(out.get("high500",0),centre-max(heights))
    # A band must include both edges of the airport cell along its axis.
    def contrast(y,x,along_x):
        a,b=(5,0) if along_x else (0,5)
        lo,centre,hi=(value(frame,y+n*a,x+n*b) for n in (-1,0,1))
        return None if None in (lo,centre,hi) else min(lo,hi)-centre

    for along_x,name in [(True,"troughEW"),(False,"troughNS")]:
        across,along=(s,w) if along_x else (w,s)
        scores=[]
        for line in (across,across+5):
            for first in (along-5,along):
                strip=[contrast(line,k,True) if along_x else contrast(k,line,False)
                       for k in (first,first+5,first+10)]
                if None not in strip:
                    scores.append((min(strip),line))
        if scores:
            out[name]=max(scores)[0]
            axes={line for score,line in scores if score>=.5}
            if len(axes)==1 and len(scores)==4:
                out[name+"Axis"]=axes.pop()

    # Only compare complete northern rows at identical valid times.
    if lat>=15:
        def northern(grid):
            north=[value(grid,26,x) for x in XS]
            lower=[value(grid,16,x) for x in XS]
            if None in north+lower:
                return None
            return mean(north)-mean(lower),mean(north[-2:])-mean(north[:2]),mean(north)
        # Look for two adjacent pressure transects near the site, including
        # the nearest meridian. This is a surface background, not a cold surge.
        if lat>=16:
            transects={}
            for x in cols:
                a,b,c=(value(frame,y,x) for y in (26,21,16))
                if None not in (a,b,c):
                    transects[x]=a>b>c and a-c>=3
            if len(transects)==3:
                out["northFlank"]=int(transects[near_x] and any(
                    transects[x] for x in cols if abs(x-near_x)==5))
        now,then=northern(frame),northern(previous)
        if now:
            out["northGap"],out["eastBias"]=now[:2]
        if then and now:
            out.update(oldGap=then[0],oldBias=then[1],northChange=now[2]-then[2])

    # Western land points, away from the offshore edge. Reject underground 850 hPa.
    if lat>=15 and 101<=lon<=111:
        west=[frame.get((y,x),{}) for y in (16,21) for x in (96,101)]
        east=[frame.get((y,x),{}) for y in (16,21) for x in (106,111)]
        if all(p.get("p") is not None for p in west+east):
            out["westDeficit"]=mean(p["p"] for p in east)-mean(p["p"] for p in west)
            valid=[p for p in west if (p.get("ps") or 0)>850 and p.get("t850") is not None
                   and p.get("t2") is not None]
            if len(valid)>=3:
                out["westT2"]=mean(p["t2"] for p in valid)
                out["westT850"]=mean(p["t850"] for p in valid)

    # Nearest meridian, with two independent cross-sections bracketing the airport.
    x=min(XS,key=lambda k:abs(k-lon))
    cuts=[[value(frame,y,j,"z500") for j in (x-5,x,x+5)] for y in (s,s+5)]
    if all(None not in row for row in cuts):
        out["zDiff"]=mean(b-(a+c)/2 for a,b,c in cuts)
        out["upperLow"]=min(min(a,c)-b for a,b,c in cuts)
        out["upperHigh"]=min(b-max(a,c) for a,b,c in cuts)
    return out


def report(frames,lat,lon):
    corners=box(lat,lon)
    profiles={t:cell_profile(g,corners) for t,g in frames.items()}
    rows={}
    for t,g in frames.items():
        prev=(datetime.fromisoformat(t)-timedelta(days=1)).isoformat(timespec="minutes")
        a=profiles[t]
        a.update(spatial_signals(g,frames.get(prev,{}),corners,lat,lon))
        if t[11:] not in ("00:00","06:00","12:00","18:00"):continue
        split,checks=tests(a,profiles.get(prev,{}),g)
        blocked=[f"{lat}°B {lon}°Đ ({g[lat,lon]['ps']:.0f} hPa)" for lat,lon in corners
                 if g.get((lat,lon),{}).get("ps") is not None and g[lat,lon]["ps"]<=925]
        # Match only the levels actually needed by each regional check.
        for check in checks[split:]:
            if check[1]!=-1:
                continue
            label=check[0]
            for level in (925,850,700,200):
                if str(level) not in label and not (level==850 and label=="Ẩm thấp, khô tầng giữa"):
                    continue
                masked=[f"{y}°B {x}°Đ" for y,x in corners
                        if 0 < (g.get((y,x),{}).get("ps") or 9999) <= level]
                if masked:
                    check[1]=-2
                    check[2]=f"Mực {level} hPa nằm tại hoặc dưới mặt đất mô hình ở "+", ".join(masked)+". Không đủ bốn góc để đánh giá toàn ô."
                    break
        rows[t]=dict(blocked=blocked,split=split,checks=checks,profile=a,corners=corners,count=len(g),total=25,
                     grid=[[y,x,p['p'],p.get('d850'),p.get('s850')] for (y,x),p in sorted(g.items(),reverse=True)])
    return profiles,rows
