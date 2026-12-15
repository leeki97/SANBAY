# Tách SANBAY_DATA và SANBAY thành hai repo

## SANBAY_DATA

Chép nội dung thư mục `SANBAY_DATA/` vào gốc repo thu thập hiện tại. Thay workflow cũ tại `.github/workflows/collect.yml`. Workflow mới chỉ có bước tải và ghi bảng `public.sanbay_raw_runs`. Các tệp công thức cũ trong repo có thể dọn sau khi kiểm tra workflow. Trình thu thập dùng `raw_store.py`.

Chạy `SANBAY_DATA/setup-raw.sql` trong SQL Editor của dự án Supabase chứa số liệu gốc. Nếu đã chạy `setup.sql` của gói trước và thấy bảng `sanbay_raw_runs`, có thể dùng bảng hiện có. Repo này dùng `SUPABASE_URL` và `SUPABASE_SECRET_KEY` của kho gốc.

## SANBAY

Chép thư mục `forecast_worker/` và tệp `.github/workflows/forecast.yml` vào đúng đường dẫn trong repo SANBAY. Mã web và thư mục giao diện không nằm trong gói này.

Chạy `SANBAY/forecast_worker/setup-products.sql` tại dự án Supabase có bảng `sanbay_runs` đang được web đọc. Nếu bảng đã có hai cột `raw_cycle` và `formula_version` từ gói trước thì có thể dùng tiếp. Bộ tính ghi sản phẩm vào bảng này.

- Khi hai bảng cùng một dự án, cấu hình riêng trong Secrets của repo SANBAY hai tên `SUPABASE_URL` và `SUPABASE_SECRET_KEY` của dự án đó.
- Khi hai bảng ở hai dự án, dùng hai tên trên cho kho sản phẩm. Thêm `SANBAY_RAW_SUPABASE_URL` và `SANBAY_RAW_SUPABASE_SECRET_KEY` cho kho gốc. Khóa đọc hiện có của web vẫn trỏ đến kho sản phẩm.

Chạy `SANBAY_DATA` trước để có bản số liệu gốc. Sau đó vào Actions của repo SANBAY, chạy `SANBAY_FORECAST`, nhập `VVTX` nếu muốn thử với Thọ Xuân. Để trống `cycle` để dùng bản mới nhất. Khi một lần tải kéo dài qua giờ chạy bộ tính, lượt tính sau sẽ dùng dữ liệu đã ghi. Cách kiểm tra là tìm bản VVTX tương ứng ở hai bảng và so giờ `captured`.

Mỗi khi sửa công thức, làm trong `SANBAY/forecast_worker/forecast_engine/` và tăng `FORMULA_VERSION` trong `forecast_worker/compute.py`. Workflow `SANBAY_FORECAST` đọc lại dữ liệu đã tải và không gọi Open-Meteo.

## Dùng cho dự án khác

Schema dùng chung của `sanbay_raw_runs` gồm `name`, `cycle` (phiên IFS dùng để lập lịch), `captured` (giờ tải) và `body`. Trường `body` là JSON UTF-8 nén zlib rồi mã hóa Base64. Chuỗi sân bay dùng các khóa `best_match`, `ifs` hoặc `extra` tùy nguồn sẵn có. Chuỗi `ifs25-v1` là danh sách phản hồi 25 điểm. `hourly`, `hourly_units` và giờ mô hình được giữ trong phản hồi. Tập biến và sân bay phụ thuộc cấu hình thu thập. Thời gian lưu hiện tại là bảy ngày.

Có thể xuất một bản JSON riêng cho dự án khác. Chạy từ repo SANBAY_DATA trong môi trường đã cấu hình quyền kho gốc:

```bash
python export_raw.py site-v1-VVTX-19.9017-105.4678 vvtx-raw.json
```

Kho gốc hiện chỉ cấp quyền cho `service_role`. Có thể chia sẻ tệp JSON xuất ra cho dự án khác mà không chia sẻ khóa ghi Supabase.
