"""Tính sản phẩm từ Supabase hoặc JSON gốc, với mạng chỉ dành cho kho lưu."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path

from airports import AIRPORT_DATABASE
from central import GRID, TZ, configured_store, station_key
from forecast_engine.meteorology import calculate_airport_forecasts, parse_local_dt
from forecast_engine.shared_ifs import decode as decode_grid, box, cell_profile
from forecast_engine.nowcast import visibility_3h
from forecast_engine.aviation_diagnostics import refresh_product
from model_fields import POINTS
import site_bias
import pbl_main
import vvtx_history
import vvth_history
import terrain_physics
import fog_physics

HISTORICAL = {"VVTX": vvtx_history, "VVTH": vvth_history}

FORMULA_VERSION = "vis-3model-mist2-qc2"
SITES = {site["code"]: site for site in AIRPORT_DATABASE.values()}


def calculate(inputs, code, frames=None):
    if code == "IFS25":
        frames = decode_grid(inputs)
        return {stamp: [[y, x, values] for (y, x), values in frame.items()]
                for stamp, frame in frames.items()}
    site = SITES[code]
    corners = box(site["lat"], site["lon"])
    profiles = {t: cell_profile(frame, corners, (site["lat"],site["lon"])) for t, frame in (frames or {}).items()}
    rows, _ = calculate_airport_forecasts(inputs, site["lat"], code, profiles=profiles)
    result = [asdict(row) for row in rows]
    if not result:
        raise ValueError("Thiếu sản phẩm theo giờ.")
    if inputs.get("_model_cycles"):
        result[0]["mos_values"] = dict(result[0].get("mos_values") or {}, model_cycles=inputs["_model_cycles"])
    return result


def has_coverage(data, code, when):
    hour = when.replace(minute=0, second=0, microsecond=0)
    if code == "IFS25":
        return any(parse_local_dt(stamp) >= hour and len(frame) == len(POINTS)
                   for stamp, frame in data.items())
    return any(parse_local_dt(row["forecast_time"]) >= hour and
               any(row.get(k) is not None for k in ("visibility_m", "temperature_2m", "wind_speed_10m"))
               for row in data)


def publish(raw, products, codes, cycle=None, force=False, require_input=False):
    failed = False
    skipped = written = 0
    station_profiles = {}
    try:
        config = configured_store("sanbay_calibration").request("GET", params={
            "select":"parameters","id":"eq."+site_bias.VERSION,"limit":1}).json()
        if config and isinstance(config[0]["parameters"],dict):
            station_profiles = config[0]["parameters"]
    except Exception as exc:
        print("Dùng dự báo nền, thiếu hệ số trạm:",type(exc).__name__,flush=True)
    calibrations = {}
    try:
        item = configured_store("sanbay_calibration").request("GET", params={
            "select":"parameters","id":"eq."+pbl_main.VERSION,"limit":1}).json()
        if item and isinstance(item[0]["parameters"],dict):
            calibrations = item[0]["parameters"]
    except Exception as exc:
        print("Thiếu hệ số PBL",type(exc).__name__,flush=True)
    grids = {}
    available = {}
    for code in codes:
        name = GRID if code == "IFS25" else station_key(code, SITES[code])
        try:
            meta = raw.latest(name, metadata="cycle", cycle=cycle)
            if meta is None:
                print(code, "· chưa có số liệu gốc", flush=True)
                failed |= require_input
                continue
            stamp, source_cycle = meta
            if code != "IFS25" and source_cycle not in available:
                available[source_cycle] = bool(source_cycle and raw.latest(
                    GRID, metadata="cycle", cycle=source_cycle))
            use_grid = code != "IFS25" and available[source_cycle]
            version = FORMULA_VERSION + ("-ifs" if use_grid else "")
            if code in calibrations:
                version += "-" + pbl_main.VERSION
            params = station_profiles.get(code)
            if code in SITES and isinstance(params,dict) and params:
                version += "-" + site_bias.VERSION
            else:
                params = None
            if code in HISTORICAL and cycle is None:
                version += "-" + HISTORICAL[code].VERSION
            if code in terrain_physics.PROFILES and cycle is None:
                version += "-" + terrain_physics.VERSION
            if code in fog_physics.PROFILES and cycle is None:
                version += "-" + fog_physics.VERSION
                if code == "VVTX":
                    version += "-" + fog_physics.VVTX_REVISION
            if not force and products.published(name, stamp, version):
                skipped += 1
                continue
            record = raw.latest(name, cycle=source_cycle)
            if not record:
                raise ValueError("Không còn bản gốc, kiểm tra lại ở lượt sau")
            inputs, fetched, input_cycle = record
            if fetched < stamp:
                raise ValueError("Kho trả về dữ liệu cũ hơn mốc kiểm tra")
            if fetched != stamp and not force and products.published(name, fetched, version):
                skipped += 1
                continue
            stamp = fetched
            if use_grid and input_cycle not in grids:
                grid = raw.latest(GRID, cycle=input_cycle)
                if not grid or grid[2] != input_cycle:
                    raise ValueError("Không có lưới đúng phiên")
                grids[input_cycle] = decode_grid(grid[0])
            data = calculate(inputs, code, grids.get(input_cycle) if use_grid else None)
            if params:
                site_bias.apply(data, inputs, params, parse_local_dt)
            if code in calibrations:
                try:
                    pbl_main.apply(data, inputs, calibrations[code], parse_local_dt)
                    print(code,"PBL",sum("pbl_main" in (r.get("mos_values") or {}) for r in data))
                except Exception as exc:
                    print(code,"Bỏ qua PBL",type(exc).__name__)
            if code in HISTORICAL and cycle is None:
                changed = HISTORICAL[code].apply(data, code, stamp, parse_local_dt, publication=datetime.now(TZ))
                print(code, "MOS lịch sử thay đổi tầm nhìn", changed, flush=True)
            if code in SITES and (params or code in calibrations or (code in HISTORICAL and cycle is None) or (code in fog_physics.PROFILES and cycle is None)):
                site=SITES[code]
                corners=box(site["lat"],site["lon"])
                grid_profiles={t:cell_profile(frame,corners,(site["lat"],site["lon"])) for t,frame in (grids.get(input_cycle) or {}).items()} if use_grid else {}
                refresh_product(data,inputs,site,grid_profiles,parse_local_dt)
                if code in terrain_physics.PROFILES and cycle is None:
                    changed = terrain_physics.apply(data,code,site,stamp,parse_local_dt,publication=datetime.now(TZ))
                    print(code,"Địa hình thay đổi tầm nhìn",changed,flush=True)
                    refresh_product(data,inputs,site,grid_profiles,parse_local_dt)
                if code in fog_physics.PROFILES and cycle is None:
                    changed=fog_physics.apply(data,code,site,stamp,parse_local_dt,publication=datetime.now(TZ))
                    print(code,"FogPhysics thay đổi ngưỡng tầm nhìn",changed,flush=True)
                    refresh_product(data,inputs,site,grid_profiles,parse_local_dt)
            # Lượt tính lại lịch sử giữ giờ thu ban đầu và không đẩy bản cũ
            # lên trước bản mới trong truy vấn của web.
            reference = stamp if cycle is not None else datetime.now(TZ)
            if not has_coverage(data, code, reference):
                raise ValueError("Sản phẩm không còn giờ dự báo hợp lệ")
            products.publish(name, data, stamp, input_cycle, version)
            written += 1
            print(code, "· đã lưu sản phẩm", stamp.isoformat(), version, flush=True)
        except Exception as exc:
            print(code, "· chưa lưu sản phẩm:", type(exc).__name__, flush=True)
            failed = True
    print("Đã xuất:", written, "· đã có, bỏ qua:", skipped, "· tổng:", len(codes))
    return not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codes",
                        help="Mã cách nhau bằng dấu phẩy. IFS25 là lưới.")
    parser.add_argument("--cycle", help="Giờ khởi tạo phiên IFS, dạng ISO có múi giờ.")
    parser.add_argument("--recompute", action="store_true")
    parser.add_argument("--input", type=Path, help="Tệp JSON số liệu gốc để tính cục bộ.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--observed-at", help="Giờ quan trắc VVTX, dạng ISO.")
    parser.add_argument("--observed-m", type=float)
    args = parser.parse_args()
    selected = args.codes if args.codes is not None else os.getenv("AIRPORT_CODES", "")
    codes = list(dict.fromkeys(c.strip().upper() for c in selected.split(",") if c.strip()))
    # Legacy repository variable may still contain the retired airport.
    if args.codes is None:
        codes = [code for code in codes if code != "VVMC"]
    if args.codes is None and codes and "IFS25" not in codes:
        codes.append("IFS25")
    allowed = set(SITES) | {"IFS25"}
    if set(codes) - allowed:
        parser.error("Mã sân bay không hợp lệ.")
    if args.cycle:
        try:
            cycle = datetime.fromisoformat(args.cycle)
        except ValueError:
            parser.error("--cycle phải là mốc ISO hợp lệ.")
        if cycle.tzinfo is None:
            parser.error("--cycle cần ghi rõ múi giờ.")
        args.cycle = cycle.isoformat()
    observation = args.observed_at is not None or args.observed_m is not None
    if args.input:
        if len(codes) != 1 or args.output is None:
            parser.error("Tính cục bộ cần đúng một mã và --output.")
        data = calculate(json.loads(args.input.read_text(encoding="utf-8")), codes[0])
        if observation:
            if codes != ["VVTX"] or args.observed_at is None or args.observed_m is None:
                parser.error("Hiệu chỉnh 3 giờ cần VVTX, giờ quan trắc và số mét.")
            stamp = parse_local_dt(args.observed_at)
            if any((stamp.minute, stamp.second, stamp.microsecond)):
                parser.error("Giờ quan trắc phải là giờ tròn.")
            for row in data:
                lead = (parse_local_dt(row["forecast_time"]) - stamp).total_seconds() / 3600
                if lead in (1, 2, 3):
                    row["visibility_nowcast_m"] = visibility_3h(row["visibility_m"], args.observed_m, int(lead))
                    row["visibility_observed_at"] = stamp.isoformat()
        args.output.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        return 0
    if args.output or observation:
        parser.error("--output và quan trắc nhập tay cần --input.")
    raw = configured_store("sanbay_raw_runs")
    products = configured_store("sanbay_runs")
    expected = args.codes is not None or args.cycle is not None
    success = publish(raw, products, codes or [*SITES, "IFS25"], args.cycle, args.recompute, expected)
    if not args.cycle and (not codes or "VVTX" in codes):
        try:
            from tx_publish import publish_trial
            publish_trial(products)
        except Exception as exc:
            print("VVTX thử nghiệm chưa cập nhật:",type(exc).__name__,getattr(exc,"code",""),flush=True)
            success=False
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())



