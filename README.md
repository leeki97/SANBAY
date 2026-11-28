# Hệ thống Dự báo Mưa, Dông & Khí tượng Sân bay Việt Nam (v4.38.0)

## Cấu trúc thư mục
- `app.py`: Điểm khởi chạy Streamlit chính, điều phối bộ lọc, thẻ chỉ số, bản tin hình thế, bảng, biểu đồ và xuất CSV.
- `airports.py`: Danh sách 23 sân bay/khu vực, tham số địa hình (`valley_basin`, `delta`, `coastal`, `highland`), biến Open-Meteo và các tùy chọn hiển thị.
- `meteorology.py`: Tải dữ liệu Open-Meteo (cache 3h theo mốc `:30`), xử lý fallback số liệu tầng cao, hiệu chỉnh tầm nhìn/gió/PoP/dông, phân loại dạng mây/đối lưu và phân tích hình thế synoptic.
- `ui/styles.py`: CSS giao diện và màn hình đăng nhập.
- `ui/charts_tables.py`: Bảng ngang cố định hàng/cột, kéo chuột ngang và 3 biểu đồ Plotly.
- `ui/presentation.py`: Nạp tài liệu thuyết trình tự động từ `docs_Khi_tuong_hang_khong/` và modal kiến thức khí tượng hàng không.
- `docs_Khi_tuong_hang_khong/`: Thư mục chứa file `.md`, `.txt`, `.docx` thuyết trình tùy chỉnh (nếu có).

## Chạy ứng dụng
```bash
streamlit run app.py
```
