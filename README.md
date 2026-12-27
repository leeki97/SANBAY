# SANBAY và SANBAY_DATA

Cài SANBAY_DATA trước. Giữ bản web đang chạy cho tới khi kho có dữ liệu. Hai gói là hai thư mục gốc độc lập. Không đưa khóa vào mã nguồn hoặc tệp tải lên GitHub.

## 1. Tạo kho Supabase

Tạo dự án tại [Supabase](https://supabase.com/dashboard). Trong SQL Editor mở New query, dán nội dung setup.sql của SANBAY_DATA và chạy một lần. Bảng sanbay_runs dành riêng cho dự báo mô hình. Khóa công khai có quyền đọc mọi bản dự báo trong bảng. Không đưa số liệu riêng tư vào bảng này.

Trong phần Connect và Settings → API Keys, lấy URL dự án dạng https://xxx.supabase.co, khóa publishable và khóa secret. Khóa secret có quyền cao, chỉ lưu trong GitHub Actions Secrets của kho thu thập. Dùng dự án riêng nếu cần cách ly với dữ liệu khác.

## 2. Bộ thu thập SANBAY_DATA

1. Giải nén SANBAY_DATA.zip vào kho GitHub riêng. Đưa các tệp lên nhánh mặc định, để collect.py và requirements.txt ở gốc. Kiểm tra có cả .github/workflows/collect.yml. Nếu thiếu thư mục ẩn, dùng Add file → Create new file và nhập đường dẫn này rồi dán nội dung tệp.
2. Trong Settings → Secrets and variables → Actions → Secrets, thêm hai Repository secrets là SUPABASE_URL và SUPABASE_SECRET_KEY.
3. Mặc định tính đủ 21 sân bay (không gồm VVMC). Để thử ít điểm, đặt Repository variable AIRPORT_CODES thành VVTX,VVYB trong mục Variables. Xóa biến để chạy đầy đủ. Lưới 25 điểm luôn dùng chung. Sân bay ngoài danh sách thử chưa có bản mới.
4. Vào Actions → SANBAY_DATA → Run workflow. Kiểm tra log và bảng sanbay_runs. Sau lượt đầy đủ đầu tiên, cần có 21 tên sân bay và ifs25-v1. Có thể kiểm tra bằng truy vấn sau.

```sql
select name, max(captured) at time zone 'Asia/Ho_Chi_Minh' as gio_vn
from public.sanbay_runs group by name order by name;
```

Lịch dự kiến theo giờ Việt Nam là 00h17, 03h17, 06h17, 09h17, 12h17, 15h17, 18h17 và 21h17. Giờ chạy thực tế có thể trễ. Lưới chỉ tải khi chưa có bản trong nửa ngày hiện tại. Chạy lại cùng kỳ sẽ bỏ qua chuỗi đã lưu. Đây là giờ thu thập, không phải giờ phát hành mô hình.

Giữa hai chuỗi có khoảng nghỉ 8 giây. Khi bị 429 chương trình dừng lượt, giữ dữ liệu đã ghi, ưu tiên các chuỗi thiếu hoặc cũ nhất vào lượt sau. Không chạy lại liên tục. Nếu thường xuyên thiếu dữ liệu, giảm danh sách sân bay hoặc giảm số lần chạy. Kiểm tra hạn mức Open-Meteo, dung lượng Supabase và thời lượng GitHub Actions. Một lần tải sân bay có thể có nhiều yêu cầu, lưới có nhiều vị trí.

## 3. Web SANBAY

Giải nén SANBAY_WEB.zip. Dùng thư mục này cho mã nguồn web, giữ cấu trúc panel. Sao lưu mã cũ và cơ sở dữ liệu trước khi thay đổi. Nếu đã tùy chỉnh airports.py, đồng bộ tọa độ và mã sân bay ở cả hai kho. Giữ phiên bản cấu trúc dữ liệu của hai gói đồng nhất.

Trong Streamlit Cloud → Settings → Secrets, thay giá trị mẫu và lưu cấu hình dưới đây. Khi chạy cục bộ có thể dùng .streamlit/secrets.toml. Tuyệt đối không dùng khóa secret cho web.

```toml
SUPABASE_URL = "https://xxx.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_..."
```

Chạy app.py. Chọn Thọ Xuân, xem giờ bản lưu, lưới 25 điểm và chuyển sang sân bay khác. Nút Đọc lại từ kho bỏ qua bộ nhớ đệm 5 phút cho sân bay đang xem và lưới. Nút này không chạy GitHub Actions. Web không tự gọi Open-Meteo.

## 4. Dữ liệu dự phòng

Mỗi lần ghi thành công, bộ thu thập dọn các phiên bản của chính chuỗi đó đã quá 7 ngày. Đây là lịch sử dự báo đã xử lý, không phải quan trắc METAR. Chuỗi ngừng thu có thể còn bản cũ. Web đọc phiên bản mới nhất, lưu dự phòng vào sanbay_saved.sqlite3 và giữ chức năng đối chiếu 24 giờ theo các bản đã mở trên máy chủ web. Lịch sử đối chiếu cục bộ không tự nhập toàn bộ các kỳ trên Supabase.

Nếu mất kết nối, web dùng bản cục bộ còn giờ dự báo và ghi rõ thời điểm. Máy chủ mới chưa có bản dự phòng cần kết nối kho ít nhất một lần. Dữ liệu cũ có thể khác tình hình hiện tại. Không dùng thay bản tin khí tượng hàng không chính thức.

[GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Khóa Supabase](https://supabase.com/docs/guides/api/api-keys) · [Open-Meteo](https://open-meteo.com/)


## Adaptive Physics–MOS V3.0

V3 là lớp riêng dùng METAR từng sân bay, không ghi đè kho nền `site-v1-*` hay dữ liệu gốc. Workflow `SANBAY Adaptive Physics-MOS V3` chạy mỗi 30 phút, dùng cùng khóa máy chủ Supabase hiện có. METAR quốc tế AWC được lấy một lần theo danh sách 21 ICAO; kho `sanbay_metar` cũ chỉ bổ sung lịch sử tầm nhìn. Bản ngày METAR đầy đủ được giữ theo tên `adaptive-metar-v3-ICAO`, và kết quả độc lập theo `adaptive-v3-site-v1-ICAO-lat-lon`. Các chuỗi hưởng thời hạn lưu 7 ngày hiện có, không yêu cầu đổi bảng hoặc RLS.

V3 xử lý tầm nhìn thịnh hành, T/Td, gió vectơ, trần BKN/OVC nếu có số đo rõ ràng. VV, RVR, CAVOK và QNH giữ ngữ nghĩa riêng; QNH chỉ đối chiếu quan trắc (không coi áp suất bề mặt mô hình là QNH). Phần METAR mới dùng tối đa 90 phút và hạn đích 3 giờ từ bản tin. Hệ số suy giảm là thiết kế bảo thủ, không phải tham số MOS khí hậu đã huấn luyện. Không tự tăng tầm nhìn nền dưới 3000 m hay trần nền dưới 1000 ft chỉ vì bản METAR cũ thuận lợi.

Kiểm định hồi cứu so cùng sân bay, cùng phiên bản công thức nền, giả định thời gian phát hành = thời điểm thu +60 phút và METAR lịch sử có độ trễ 15 phút. Đây chỉ là đối chiếu, không cho phép bật hiệu chỉnh. Cổng tiến cứu đóng khi thiếu báo cáo độc lập: cần ít nhất 3 ngày/48 cặp trước kỳ kiểm định và 3 ngày/48 cặp kiểm định, tối thiểu 5 ca mỗi ngưỡng tầm nhìn 1000/3000 m, MAE giảm ít nhất 5% và không tăng miss/false alarm ở cả hai ngưỡng. Chỉ tầm nhìn có cổng kích hoạt; T/Td, gió và trần mây tiếp tục shadow đến khi có dữ liệu kiểm định thích hợp. Phiên bản nền thay đổi sẽ yêu cầu kiểm định lại. V3 chưa phải hệ thống nghiệp vụ được phê duyệt.

`python -m unittest test_adaptive_mos -v` trong forecast_worker kiểm tra ngữ nghĩa METAR và cổng dữ liệu. `python adaptive_publish.py --verify-only` chỉ đọc, không xuất sản phẩm; workflow ghi artifact adaptive_report.json. Web và iOS chỉ dùng V3 khớp chính xác thời điểm bản nền. Nếu không có METAR/có lỗi, giá trị nền giữ nguyên. 
