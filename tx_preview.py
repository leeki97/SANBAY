"""Read-only VVTX comparison. No observation or archive writes."""
from datetime import timedelta
from pathlib import Path
import sys
import json
from types import SimpleNamespace
import urllib.request, urllib.parse
import pandas as pd
import numpy as np
from tx_layers import selective, additions

IFS = dict(zip("visibility temperature_2m dew_point_2m cloud_cover_low wind_speed_10m precipitation cloud_cover weather_code wind_direction_10m wind_gusts_10m pressure_msl".split(),
               "v t td low wind rain cloud wx wind_direction_10m wind_gusts_10m pressure_msl".split()))
UNITS = dict(zip(IFS, ["m","°C","°C","%","km/h","mm","%","wmo code","°","km/h","hPa"]))
GFS = {"surface_pressure":"hPa"}
for level in (925,850):
    for key,unit in zip(("temperature","relative_humidity","wind_speed","wind_direction"),("°C","%","km/h","°")):
        GFS[f"{key}_{level}hPa"]=unit

def download(day, model):
    keys=IFS if model=="ecmwf_ifs" else GFS
    url=("https://single-runs-api.open-meteo.com/v1/forecast?" +
                     urllib.parse.urlencode(dict(latitude=19.9017,longitude=105.4678,models=model,
                                 run=day,hourly=",".join(keys),forecast_days=4)))
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)

def frame(raw, units, day):
    if (raw["utc_offset_seconds"]!=0 or abs(raw["latitude"]-19.9017)>.16
            or abs(raw["longitude"]-105.4678)>.16
            or any(raw["hourly_units"].get(k)!=v for k,v in units.items())):
        raise ValueError("Sai điểm hoặc đơn vị")
    h=raw["hourly"]
    times=pd.to_datetime(h["time"][:73])
    if not times.equals(pd.date_range(day,periods=73,freq="h")):
        raise ValueError("Lệch phiên")
    return pd.DataFrame({key:h[key][:73] for key in units},index=times).replace([np.inf,-np.inf],np.nan)

def compute(day,ifs,gfs):
    # Worker modules use model_fields as a top-level import.
    worker=str(Path(__file__).resolve().parent/"forecast_worker")
    if worker not in sys.path:
        sys.path.append(worker)
    from forecast_worker.forecast_engine import meteorology as met
    d=frame(ifs,UNITS,day).rename(columns=IFS).join(frame(gfs,GFS,day))
    d["utc"]=d.index
    d["cycle"]=pd.Timestamp(day)
    d["lead"]=range(73)
    h={k:v[:73] for k,v in ifs["hourly"].items()}
    h["time"]=(d.index+pd.Timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M").tolist()
    local=dict(hourly=h,hourly_units=ifs["hourly_units"],utc_offset_seconds=25200)
    vis,_=met._ifs_bundle(local,"VVTX",True)
    rows=[SimpleNamespace(forecast_time=t,visibility_m=vis.get(met.parse_local_dt(t)),
                 precipitation=h["precipitation"][i],weather_code=h["weather_code"][i],
                 cloud_cover_low=h["cloud_cover_low"][i],drizzle_risk=h["weather_code"][i] in (51,53,55,56,57),
                 mos_values={},vis_source="IFS") for i,t in enumerate(h["time"])]
    met._apply_mist(rows,dict(ifs=local),"VVTX")
    d["base"]=[r.visibility_m for r in rows]
    event=selective(d)
    a=additions(d)
    from tx_optics import predict, score, band
    optical=predict(d,a)
    classes=band(score(d.base,optical.mix))
    valid=a.valid & d[list(IFS.values())].notna().all(axis=1) & d.base.notna()
    return [(h["time"][i],i,bool(event.iloc[i]) if valid.iloc[i] else None,
             d.base.iloc[i],a.rh925.iloc[i],a.rh850.iloc[i],
             [int(classes[i]),*[None if pd.isna(x) else round(float(x),1)
                 for x in optical.iloc[i][["k","g","sw"]]]]) for i in range(12,73)]

def show(st,now,hours,loader):
    def close_trial():
        st.session_state.tx_open=False

    @st.dialog("Thọ Xuân · Tầm nhìn dưới 3 km",width="large",on_dismiss=close_trial)
    def comparison():
        st.caption("Thử nghiệm 12–72 giờ · Chỉ để đối chiếu. Không dùng để điều hành bay.")
        st.caption("Bảng chính giữ nguyên. Bản vi vật lý chưa giảm được bỏ sót trên toàn hạn.")
        with st.expander("Kiểm chứng với 1.563 giờ METAR · 02/10–11/12/2026"):
            st.caption("38 phiên 00 UTC · Mỗi giờ lấy hạn ngắn nhất có dữ liệu. Hiệu chỉnh tháng 4–9. So sánh cũ → mới, đơn vị giờ.")
            st.table([{"Ngưỡng":h,"Thực tế":n,"Bỏ sót":m,"Báo giả":f}
                for h,n,m,f in [("< 500 m",5,"4 → 5","54 → 51"),("< 1 km",15,"7 → 8","70 → 63"),("< 3 km",73,"40 → 43","96 → 101")]])
            st.caption("Dưới 500 m và 1 km so với nền IFS đã xử lý. Dưới 3 km so với quy tắc cũ. Chỉ có 5 giờ dưới 500 m. Mẫu đã dùng đánh giá các thử nghiệm trước.")
            st.caption("Riêng +12–24h dưới 3 km, bỏ sót 24 → 16 nhưng báo giả 34 → 40. Chưa đạt mục tiêu.")
        with st.spinner("Đang đọc dự báo đã lưu…"):
            cycle,result=loader()
        if not result:
            st.warning("Chưa đọc được phiên đủ dữ liệu còn hiệu lực.")
            st.caption("Máy chủ kiểm tra nguồn mỗi 15 phút. Bảng giờ chính vẫn dùng dự báo đã lưu.")
            return
        web={h['stamp']:h.get('visibility_m') for h in hours}
        local=cycle.astimezone(now.tzinfo)
        st.markdown(f"**Khởi báo {local:%Hh %d/%m} giờ VN** · {cycle:%H UTC %d/%m}")
        st.caption("Máy chủ kiểm tra mỗi 15 phút kể cả khi đóng web. Chỉ cập nhật khi IFS và GFS đủ 61 mốc cùng phiên.")
        st.caption("Hạn tính từ giờ khởi báo. Bảng giờ chính có thể dùng phiên khác. Công thức mới chỉ được kiểm chứng trên phiên 00 UTC.")
        start=now.strftime("%Y-%m-%dT%H:00")
        past=st.checkbox("Hiện cả giờ đã qua",key="tx_show_past")
        compare=st.checkbox("So sánh vi vật lý · 500 m, 1 km, 3 km",key="tx_micro")
        details=False
        if compare:
            st.caption("Nước lỏng ước tính, giả định 120 hạt/cm³. Phân nhóm từ nền IFS và suy giảm quang học. Khi thiếu tín hiệu, điểm dùng nền IFS. Không dùng METAR đầu vào.")
            details=st.checkbox("Xem từng công thức",key="tx_micro_details")
            if details:
                st.caption("Kunkel và Gultepe chỉ xét giọt sương. SW99 xét thêm mưa. Dấu — khi không ước tính được đóng góp. Các cột này không phải tầm nhìn tổng hợp.")
            if len(result[0])<7:
                st.info("Đang chờ máy chủ tính bản vi vật lý cho phiên đủ dữ liệu.")
        data=[]
        for stamp,i,event,base,rh1,rh2,*extra in result:
            if not past and stamp<start:continue
            def metres(v):
                return "—" if pd.isna(v) else ("≥10 km" if v>=10000 else f"{v:.0f} m")
            fields={}
            if compare and extra:
                group,k,g,sw=extra[0]
                fields["Vi vật lý"]={500:"< 500 m",1000:"500–<1.000 m",3000:"1–<3 km",0:"≥ 3 km"}[group]
                if details:
                    fields.update({name:metres(value) for name,value in zip(("Kunkel","Gultepe","SW99"),(k,g,sw))})
            data.append({"Giờ VN":pd.Timestamp(stamp).strftime("%Hh %d/%m"),**fields,
                         "Thử nghiệm":"Thiếu dữ liệu" if event is None else ("< 3 km" if event else "≥ 3 km"),
                         "Web":metres(web.get(stamp)),"Hạn":f"+{i}h","Nền IFS":metres(base),
                         "RH 925 / 850":"—" if pd.isna(rh1+rh2) else f"{rh1:.0f}% / {rh2:.0f}%"})
        st.dataframe(pd.DataFrame(data),hide_index=True,width="stretch",height=420)
        st.caption("Dùng độ ẩm, nghịch nhiệt, vận chuyển ẩm và địa hình. Không dùng METAR làm đầu vào. Dữ liệu từ Open-Meteo.")
    comparison()
