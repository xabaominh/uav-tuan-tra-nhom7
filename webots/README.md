# Cảnh tuần tra trong Webots

Drone Mavic 2 Pro bay theo telemetry của máy chủ. Camera trên drone gửi ảnh vào cùng luồng với website, app và desktop, và máy chủ nhận diện người trong ảnh đó.

## Chạy

1. Bấm đúp `CHAY-DEMO.bat` và đợi website hiện lên.
2. Bấm đúp `CHAY-WEBOTS.bat`.
3. Trên website: giao lộ trình rồi bấm cất cánh. Drone trong Webots bay theo.

Kéo chuột để xoay góc nhìn, lăn chuột để phóng to. Góc nhìn tự đi theo drone.

## Cần biết

- Vị trí UAV lấy từ telemetry (firmware ước lượng từ GPS và cảm biến). Webots chỉ hiển thị, không mô phỏng lực bay. Hình chậm hơn telemetry khoảng 1 giây vì phải nội suy giữa hai bản tin.
- Camera là camera mô phỏng, không phải camera gắn trên ESP32.
- Webots giành quyền phát camera khi mới mở. Tắt Webots thì camera ảo trên website phát lại.
- Nhà và cây lấy từ `canh.json`, cùng vị trí với cảnh 3D trên website.
- Mở cảnh này không cần mạng, vì mô hình đã có trong `protos/`. Mô hình trong đó là của Cyberbotics, theo giấy phép ghi ở đầu mỗi tệp.
- Webots trên máy nhiều Python có thể chọn nhầm bản. `CHAY-WEBOTS.bat` ghi đúng bản cần dùng vào `controllers/uav_telemetry/runtime.ini`.

| Dòng chữ trên cảnh | Việc cần làm |
|---|---|
| Chưa nối được máy chủ | Chạy `CHAY-DEMO.bat`, Webots tự nối lại |
| Đã nối máy chủ, đang chờ UAV | Kiểm tra UAV ảo hoặc Wokwi đã chạy chưa |
| camera không gửi | Nguồn khác đang phát, chọn lại nguồn trên website |
