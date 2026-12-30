# App và desktop điều khiển UAV tuần tra

Một dự án Flutter cho hai sản phẩm. Chạy trên Android thì ra app điện thoại, chạy trên Windows thì ra trạm điều khiển.

## Cài đặt

1. Cài Flutter bản ổn định (mã này viết và kiểm tra với 3.50.4).
2. Để dựng app: cài Android Studio kèm Android SDK.
3. Để dựng desktop: cài Visual Studio, chọn mục "Desktop development with C++". Bật Developer Mode của Windows.
4. Chạy `flutter doctor` cho tới khi hai mục Android và Visual Studio đều xanh.

## Chạy thử không cần Wokwi

Bấm đúp `CHAY-DEMO.bat` ở thư mục gốc rồi đăng nhập website. Đăng nhập app và desktop bằng cùng tài khoản. Muốn có hình camera thì phải giữ website mở. Mở cửa sổ lệnh khác:

```
cd app
flutter pub get
flutter run -d windows        # trạm điều khiển
flutter run -d <mã thiết bị>  # app, xem mã bằng flutter devices
```

`may_chu_gia/` là máy chủ giả dùng lúc viết app, không có camera. Không cần dùng nữa.

Địa chỉ máy chủ ở màn hình đăng nhập:

| Chạy trên | Nhập |
|---|---|
| Desktop cùng máy với máy chủ | http://localhost:8000 |
| Máy ảo Android | http://10.0.2.2:8000 |
| Điện thoại thật, cùng WiFi | http://IP-của-máy-chủ:8000 |

Điện thoại không vào được thì kiểm tra tường lửa Windows đã cho phép cổng 8000 chưa.

## Dựng bản nộp

```
flutter build apk --release      # build/app/outputs/flutter-apk/app-release.apk
flutter build windows --release  # build/windows/x64/runner/Release (nộp cả thư mục)
```

## Mã nguồn

| Tệp | Việc |
|---|---|
| lib/mo_hinh.dart | Kiểu dữ liệu bay, cảnh báo, tạo CSV |
| lib/ket_noi.dart | Gọi REST và mở WebSocket theo API-APP.md |
| lib/dieu_khien.dart | Trạng thái chung, nối lại khi mất mạng, theo dõi phản hồi lệnh |
| lib/man_hinh/giao_dien.dart | Màu, kiểu chữ, kiểu nút dùng chung |
| lib/man_hinh/hanh_trinh.dart | Hình đường bay, bốn nút lệnh, nút dừng khẩn cấp |
| lib/man_hinh/chung.dart | Số đo, danh sách cảnh báo, thông báo |
| lib/man_hinh/dang_nhap.dart | Đăng nhập, chọn giao diện theo thiết bị |
| lib/man_hinh/camera.dart | Hình camera và khung quanh người |
| lib/man_hinh/dien_thoai.dart | Giao diện app |
| lib/man_hinh/may_tinh.dart | Đồ thị, lái tay, nhật ký CSV |
| test/ung_dung_test.dart | 30 bài kiểm tra, chạy bằng `flutter test` |
