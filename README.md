# MH Rhino Voronoi

Dự án bóc và trải khối Voronoi trong Rhino, lưu riêng tư để tiếp tục trên máy khác.

- `src/MHBocVoronoi5Mat.py`: bản 2.10, xử lý module 5 mặt. Đây là script chính đang phát triển.
- `src/MHBocVoronoi.py`: bản 1.15, công cụ khác; không thay thế lẫn nhau.
- `docs/BAN_GIAO.txt`: yêu cầu đã thống nhất, kiến trúc, các lỗi đã sửa và giới hạn kiểm thử.
- `docs/MAY_KHAC.txt`: hướng dẫn clone, pull, commit và push bằng tiếng Việt.
- `archive/chat/conversation.txt` và `.json`: bản lưu các tin nhắn người dùng/trợ lý truy xuất được từ chat, không bao gồm suy luận nội bộ hay log công cụ.
- `archive/images/manifest.json`: danh sách 12 ảnh cũ; các file gốc trong thư mục tạm đã không còn tại ngày sao lưu. Không có bản nhị phân ảnh trong repo.
- `tests/verify_in_rhino.py`: kiểm tra trên khối do bạn chọn trong Rhino, không sửa mô hình đang mở.
- `tests/historical/`, `tests/reports/`, `archive/versions/`: lịch sử kiểm thử và các bản trước để đối chiếu.

## Chạy trên máy khác

1. Đăng nhập GitHub bằng tài khoản được quyền truy cập repo riêng tư và clone về máy.
2. Cài Rhino 8/9 có giấy phép sử dụng; mở file `.3dm` cần bóc. Mô hình công trình không nằm trong repo này.
3. Trong Rhino dùng `_RunPythonScript`, chọn `src/MHBocVoronoi5Mat.py`.
4. Chọn các thông số trong hộp thoại, chọn khối và đặt bản trải theo lệnh. Chọn bản 2.10 nếu cần các sửa lỗi M/L.
5. Nếu muốn dùng cấu hình đã lưu: sao chép `config/MHBocVoronoi5Mat.settings.example.json` thành `src/MHBocVoronoi5Mat.settings.json`. Đây là cấu hình của máy cũ; hãy kiểm tra trước khi cắt.

Script dùng RhinoCommon, .NET và `scriptcontext`; không chạy trực tiếp bằng Python thuần hay môi trường cloud Linux. Cloud có thể đọc/sửa code; kiểm thử hình học cần Rhino tương ứng.

## Tiếp tục bằng Codex

Mở thư mục repo trong Codex trên máy mới và gửi: "Đọc AGENTS.md và docs/BAN_GIAO.txt, rồi tiếp tục dự án MH Rhino Voronoi. Chưa thay đổi code cho đến khi tôi mô tả yêu cầu tiếp theo."

Bản lưu chat là dữ liệu tham khảo, không tự nhập thành chính cuộc chat cũ. Không cam kết đồng bộ lịch sử ứng dụng giữa máy chỉ bằng Git.

## Trạng thái sao lưu

Code lấy từ file cài đang chạy trong thư mục `ISO RHINO BOC TACH/py`, không lấy bản sao `CHATGPT/MHBocVoronoi5Mat.py` đã phát hiện lỗi cú pháp. Hash nguồn ghi tại `docs/source-manifest.json`. Không thay đổi file cài Rhino khi đóng gói.

Các báo cáo kiểm thử cũ ghi nhận kết quả tại thời điểm chạy, không có nghĩa đã kiểm tra lại hình học vào ngày sao lưu. Xem giới hạn và cách kiểm tra lại trong bản bàn giao.
