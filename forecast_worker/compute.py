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
from forecast_engine.shared_ifs import decode as decode_grid
from forecast_engine.nowcast import visibility_3h
from model_fields import POINTS

FORMULA_VERSION = "all-vis-3h-exp1"
SITES = {site["code"]: site for site in AIRPORT_DATABASE.values()}


def calculate(inputs, code):
    if code == "IFS25":
        frames = decode_grid(inputs)
        return {stamp: [[y, x, values] for (y, x), values in frame.items()]
                for stamp, frame in frames.items()}
    rows, _ = calculate_airport_forecasts(inputs, SITES[code]["lat"], code)
    result = [asdict(row) for row in rows]
    if not result:
        raise ValueError("Thiếu sản phẩm theo giờ.")
    return result


def has_coverage(data, code, when):
    hour = when.replace(minute=0, second=0, microsecond=0)
    if code == "IFS25":
        return any(parse_local_dt(stamp) >= hour and len(frame) == len(POINTS)
                   for stamp, frame in data.items())
    return any(parse_local_dt(row["forecast_time"]) >= hour for row in data)


def publish(raw, products, codes, cycle=None, force=False, require_input=False):
    failed = False
    skipped = written = 0
    for code in codes:
        name = GRID if code == "IFS25" else station_key(code, SITES[code])
        try:
            stamp = raw.latest(name, metadata=True, cycle=cycle)
            if stamp is None:
                print(code, "· chưa có số liệu gốc", flush=True)
                failed |= require_input
                continue
            if not force and products.published(name, stamp, FORMULA_VERSION):
                skipped += 1
                continue
            record = raw.latest(name, cycle=cycle)
            if not record:
                raise ValueError("Không còn bản gốc, kiểm tra lại ở lượt sau")
            inputs, fetched, input_cycle = record
            if fetched < stamp:
                raise ValueError("Kho trả về dữ liệu cũ hơn mốc kiểm tra")
            if fetched != stamp and not force and products.published(name, fetched, FORMULA_VERSION):
                skipped += 1
                continue
            stamp = fetched
            data = calculate(inputs, code)
            # Lượt tính lại lịch sử giữ giờ thu ban đầu và không đẩy bản cũ
            # lên trước bản mới trong truy vấn của web.
            reference = stamp if cycle is not None else datetime.now(TZ)
            if not has_coverage(data, code, reference):
                raise ValueError("Sản phẩm không còn giờ dự báo hợp lệ")
            products.publish(name, data, stamp, input_cycle, FORMULA_VERSION)
            written += 1
            print(code, "· đã lưu sản phẩm", stamp.isoformat(), FORMULA_VERSION, flush=True)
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
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
