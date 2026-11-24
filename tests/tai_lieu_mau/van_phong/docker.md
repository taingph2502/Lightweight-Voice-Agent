# Chạy dịch vụ nội bộ bằng Docker

## Khởi động và dừng
Mở terminal trong thư mục dự án rồi gõ `docker compose up -d` để chạy dịch vụ. Gõ `docker compose down` để dừng.

## Xem log
Gõ `docker compose logs -f` để xem log của dịch vụ theo thời gian thực. Nhấn Ctrl C để thoát.

## Đổi cổng
Cổng mặc định là 8080. Muốn đổi cổng của server thì sửa biến PORT trong file `.env` rồi chạy lại dịch vụ.
