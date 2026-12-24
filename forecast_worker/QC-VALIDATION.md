# QC1 — kiểm soát chất lượng, chưa triển khai

Thử nghiệm bảo toàn mô hình đã hiệu chỉnh, chỉ kiểm tra chất lượng và đơn vị đầu vào,
không bịa dữ liệu cho giờ thiếu, không gán chân mây khi mô hình quang mây hoặc
mâu thuẫn. Không khẳng định độ chính xác tốt hơn trước khi đánh giá độc lập.
Đây là **chân mây ước tính**, không phải trần mây BKN/OVC.

Kiểm thử cục bộ (không dùng khóa, không ghi kho):
```sh
cd forecast_worker
python -m unittest -v test_visibility test_regime test_quality test_verify_visibility
```

## So sánh trước khi đưa vào vận hành
Chuẩn bị CSV độc lập, chưa từng dùng để hiệu chỉnh: một dòng cho mỗi ICAO,
giờ phát hành thực tế và giờ hiệu lực, METAR cùng sân bay trong ±30 phút.
Giữ nguyên các dòng thiếu dự báo. Chỉ dùng phiên mô hình có sẵn trước giờ phát hành.

```csv
icao,issued_at,valid_at,observed_at,observed_m,baseline_m,candidate_m
```

Chạy `python verify_visibility.py pairs.csv > metrics.json`.
Báo cáo theo sân bay và hạn dự báo: số ca có dữ liệu, số ca ghép chung,
MAE/sai lệch (tầm nhìn giới hạn 10 km), POD/FAR/CSI ngưỡng 500/1000/3000/5000 m.
Không so sánh chỉ trên các mẫu dễ; tỷ lệ thiếu cũng là chỉ tiêu.
Đánh giá đủ các mùa, ưu tiên VVTX và các trạm thường có mù ẩm/sương mù.
Cần đánh giá độc lập cả chân mây (phân biệt BKN/OVC), mưa, gió và dông.
Không gộp hoặc triển khai nếu chưa xác nhận sai số và tỷ lệ bỏ sót ở các nhóm nguy cơ.
