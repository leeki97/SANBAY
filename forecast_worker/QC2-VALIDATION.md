# SANBAY QC2 — bản nâng cấp tổng hợp (ứng viên)

QC1 + QC2 trong cùng Pull Request; không công bố vào kho sản phẩm. Không thay đổi
hệ số MOS/PBL đã học khi chưa đối chứng. Hiệu chỉnh thử nghiệm tính song song
(shadow); các kết quả thử nghiệm không phải TAF và không dùng để quyết định bay.

## Nội dung
- Kiểm soát nguồn theo giờ, thứ tự thời gian, UTC+7, đơn vị MOS, loại dữ liệu thiếu
  và không nối mưa tích lũy qua khoảng trống.
- Chẩn đoán bức xạ, bình lưu, mưa phùn/mây tầng, mây thấp cao nguyên: cần nhiều
  bằng chứng đồng thời; mùa và loại địa hình không tự kích hoạt sương.
- LCL nhiệt động của khối khí sát đất; không đồng nhất LCL, chân mây, trần mây
  BKN/OVC và tầm nhìn thẳng đứng. Ứng viên trần mây thấp cần mây thấp ≥75%
  ở hai mốc liền nhau, và chân mây ước tính hợp lệ. Tín hiệu quang/không đủ dữ liệu
  không bị mã hóa thành một độ cao giả.
- Đồng thuận IFS/GFS/ICON chỉ theo số thành viên thực sự có dữ liệu, không đếm
  Best Match như nguồn độc lập; dải tầm nhìn giới hạn 10 km, vector gió, chênh nhiệt.
- Nội suy song tuyến tính theo tọa độ sân bay trong ô 5°, bỏ tầng thiếu dữ liệu
  ở 4 góc. Đây vẫn là lưới thưa, không phải địa hình độ phân giải cao.
- Phương án tầm nhìn nền đồng thuận và nowcast 1–3h dùng METAR đã có trước giờ
  đích. Không nâng tầm nhìn thấp dưới 3 km chỉ vì quan trắc trước đó quang.
- Tín hiệu mưa/mưa phùn/dông và điều kiện đối lưu, không gọi điểm điều kiện là
  xác suất đã hiệu chuẩn. Bản tin theo ngày và CSV lưu các trạng thái.
- Công cụ kiểm định tầm nhìn, nhiệt độ, gió, mưa, trần mây và Brier cho mưa/dông.
  Công cụ nghiên cứu trọng số theo mùa, sân bay, hạn; yêu cầu tập độc lập sau
  mốc cắt và đủ số ca. Không tự áp dụng trọng số.

Tham chiếu: [AWC – METAR and aviation weather](https://aviationweather.gov/help/data/);
[NWS – LCL and thermodynamic parameters](https://training.weather.gov/wdtd/courses/rac/documentation/rac21-Thermodynamic-Parameters.pdf).

## Đối chứng sơ bộ thực tế 24/12/2026

Đọc kho dữ liệu hiện có, không ghi dữ liệu. 12 phiên số liệu thô từ 6 sân bay VVCI,
VVCR, VVCT, VVDN, VVNB, VVTS; METAR từ 05:00Z 22/12 đến 04:30Z 24/12, lấy
288 mốc đúng giờ tròn trong tổng 576 bản ghi. Mỗi target chọn phiên đã thu trước
target; nowcast chọn phiên đã có trước giờ quan trắc dùng hiệu chỉnh. Không dùng
quan trắc đích làm đầu vào. Tất cả tầm nhìn được giới hạn 10 km để phù hợp METAR.
Tính lại **engine tại trạm**, không có lưới IFS chung hoặc hiệu chỉnh PBL/site_bias
từ kho sản xuất trong đối chứng này; không phải so sánh toàn bộ bản tin live.

| Phương án | Mẫu chung | MAE nền (m) | MAE thử nghiệm (m) |
|---|---:|---:|---:|
| Đồng thuận mô hình QC2 | 288 | 1408,98 | 1371,91 |
| Nowcast 1 giờ | 282 | 1436,57 | 447,14 |
| Nowcast 2 giờ | 276 | 1460,76 | 765,86 |
| Nowcast 3 giờ | 270 | 1517,99 | 1057,05 |

Bản main cũ và QC2 không đổi số tầm nhìn nền trên 288 mốc (MAE 1408,98 m).
Đồng thuận mô hình: MAE giảm 2,63%, nhưng 3 ca dưới 3 km đều bị bỏ sót ở cả hai
phương án. Không có ca dưới 1 km. Nowcast 1h phát hiện 9/15 ca dưới 5 km (POD 60%,
3 báo khống), so với nền 0/15; vẫn bỏ sót cả 3 ca dưới 3 km. Đây không phải đối
chứng với nowcast đang có trên giao diện và không chứng minh ưu thế quanh năm.
ICON thiếu toàn bộ trường tầm nhìn trong 12 phiên. Không có METAR VVTX, không có
cột trần mây, mưa, gió, nhiệt hoặc dông để định lượng các yếu tố đó.
Do vậy chưa kích hoạt công thức mới thay dự báo chính.

## Tái lập (không mạng)
```sh
cd forecast_worker
python -m unittest -v test_visibility test_regime test_quality test_verify_visibility test_aviation_qc2
python archive_verify.py /path/raw_exports /path/metar.json > scores.json
python verify_visibility.py paired_visibility.csv
python verify_weather.py paired_weather.csv
python calibrate_weights.py paired_models.csv --cutoff 2026-12-01T00:00:00+07:00
```

Schema các CSV xem docstring từng công cụ. JSON đầu vào lưu cục bộ từ kho đọc;
không lưu dữ liệu thô, khóa hoặc thông tin kết nối kho vào repository.
