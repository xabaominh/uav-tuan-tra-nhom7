# UAV tuần tra thông minh - nhóm 7

| Thư mục | Nội dung |
|---|---|
| `firmware/` | Mạch Wokwi (`diagram.json`) và firmware ESP32 |
| `server/` | Máy chủ FastAPI, SQLite, cầu nối MQTT |
| `web/` | Website quản trị (React). `web/dist` là bản đã build sẵn |
| `app/` | App Android và phần mềm desktop Windows (Flutter) |
| `mo_phong/` | UAV ảo và broker để chạy demo trên một máy, không cần Wokwi |
| `webots/` | Cảnh Webots: drone bay theo telemetry và gửi hình camera |
| `tests/` | Kiểm thử logic bay trên máy tính |
| `API-APP.md` | API giữa máy chủ và các phần mềm |

## 0. Chạy nhanh trên một máy Windows

1. Cài Python từ 3.10 đến 3.14 (bản 64-bit) từ https://www.python.org/downloads/, tích ô **Add python.exe to PATH**.
2. Bấm đúp **`CHAY-DEMO.bat`**. Lần đầu cần mạng để cài thư viện, mất vài phút.
3. Trình duyệt tự mở http://localhost:8000. Tài khoản và mật khẩu in trong cửa sổ đen. Giữ cửa sổ này mở; bấm Ctrl+C để tắt.

Kịch bản demo:

1. **Lộ trình**: bấm vài điểm trên bản đồ gần UAV, lưu, rồi **Giao cho UAV**. Nên để độ cao 10 m.
2. **Giám sát**: chọn **Cảnh 3D**, bấm **Cất cánh**.
3. Khi UAV đang tuần tra, bấm **Thả người phía trước**. Camera vẽ khung quanh người và gửi cảnh báo xâm nhập kèm ảnh.
4. Thử **Tạo vật cản** và **Làm pin yếu** để thấy UAV tự tránh và tự quay về.

`CHAY-WOKWI.bat` chạy máy chủ và website với UAV trên Wokwi (mục 1). Đừng chạy cả hai cùng lúc.

### Phần mềm Windows và app Android

GitHub Actions dựng cả hai mỗi khi mã thay đổi, rồi chạy thử trên Windows Server 2025 và máy ảo Android 14. Phải chạy `CHAY-DEMO.bat` trước, rồi đăng nhập bằng cùng tài khoản với website.

- **Windows**: giải nén `UAV-desktop-windows.zip`, mở `UAV-desktop\uav_dieu_khien.exe`. Không cần cài gì thêm. Nếu Windows cảnh báo phần mềm lạ thì bấm **More info**, **Run anyway**, vì bản này chưa ký số.
- **Android**: chép `UAV-tuan-tra.apk` vào điện thoại, mở tệp và cho phép cài từ nguồn này. Điện thoại phải cùng WiFi với máy chủ. Ở ô địa chỉ, nhập dòng "Điện thoại cùng WiFi" trong cửa sổ đen. Nếu không kết nối được thì cho phép Python qua tường lửa Windows. Muốn cài bản mới hơn thì gỡ bản cũ trước.

### Xem UAV bay trong Webots (không bắt buộc)

Cài Webots, chạy `CHAY-DEMO.bat` và đợi website hiện lên, rồi bấm đúp **`CHAY-WEBOTS.bat`**. Chi tiết ở `webots/README.md`.

### Camera

Wokwi không có linh kiện camera nên hình là **camera mô phỏng**: website dựng cảnh 3D, đặt camera dưới UAV theo telemetry, chúc xuống 45° và tự zoom theo độ cao, rồi gửi ảnh JPEG lên máy chủ 10 lần mỗi giây. Máy chủ phát lại cho website, app, desktop và tìm người trong ảnh bằng YOLOX-Tiny.

- Phải có một trang website đang mở và đã đăng nhập thì mới có hình. Đừng thu nhỏ cửa sổ trình duyệt.
- Mục **Trang này phát** cho phép đổi sang webcam hoặc video có sẵn khi cần dự phòng. Hai nguồn này không khớp với vị trí UAV.
- Mỗi lúc chỉ có một nguồn. Máy nào chọn nguồn sau thì được phát.
- Cửa sổ đen báo "Không bật được nhận diện người" kèm chữ DLL thì cài [Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) rồi chạy lại. Các phần khác không bị ảnh hưởng.

## 1. Chạy UAV trên Wokwi

1. Vào https://wokwi.com, tạo dự án **ESP32 (Arduino)** mới.
2. Dán nội dung `diagram.json` và `sketch.ino` vào hai tệp cùng tên.
3. Bấm mũi tên cạnh tên tệp, chọn **New file** để thêm `flight.h`, `protocol.h`, `config.h`, `libraries.txt` rồi dán nội dung.
4. Bấm nút chạy. Serial Monitor phải hiện `MQTT da ket noi` và LED xanh sáng.

Thay đổi cảm biến khi đang chạy: bấm vào PIR (có người), HC-SR04 (khoảng cách), MPU6050 (gia tốc), biến trở (pin), nút đỏ (dừng khẩn cấp; giữ Ctrl khi bấm để nút được nhấn giữ).

Wokwi chạy chậm hơn thời gian thật, thời gian mô phỏng và tốc độ hiện ở góc phải. Đóng bớt chương trình nặng nếu thấy dưới 20%. Trên bản miễn phí, lần biên dịch đầu mất khoảng một phút.

## 2. Chạy máy chủ và website bằng tay

`CHAY-WOKWI.bat` đã làm sẵn các bước này.

```
cd server
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-camera.txt
copy .env.example .env
```

Mở `.env`, đổi `ADMIN_PASS`, rồi chạy:

```
uvicorn main:app --host 0.0.0.0 --port 8000
```

Mở http://localhost:8000 và đăng nhập bằng `admin`. Điện thoại cùng WiFi dùng địa chỉ IP của máy tính, ví dụ `http://192.168.1.10:8000`; lần đầu Windows hỏi thì cho phép qua tường lửa.

Muốn sửa website: cài Node.js, vào `web/`, chạy `npm install`, `npm run dev`; xong thì `npm run build`.

## 3. Đổi sang broker riêng

Mặc định dùng broker công cộng `broker.hivemq.com` để chạy thử ngay. Broker này không có mật khẩu, nên trước khi nộp nên đổi sang HiveMQ Cloud: tạo cluster và tài khoản, sau đó sửa cả hai nơi:

- `firmware/config.h`: `MQTT_TLS 1`, `MQTT_PORT 8883`, `MQTT_HOST`, `MQTT_USER`, `MQTT_PASS`
- `server/.env`: `MQTT_TLS=1`, `MQTT_PORT=8883` và ba mục tương ứng

## 4. Kiểm thử logic bay

Cần `g++` và mã nguồn thư viện ArduinoJson 7:

```
g++ -std=c++17 -I<ArduinoJson>/src tests/sim.cpp -o sim
python tests/test_firmware.py ./sim
```

Kiểm thử bản Python dùng cho UAV ảo, không cần cài gì: `python tests/test_firmware.py mo_phong/sim.py`

## Giới hạn cần nêu trong báo cáo

- Hình camera là ảnh mô phỏng 3D, không phải từ camera nối với ESP32. Nhà, cây, đường trong cảnh là minh họa, không phải địa hình thật. Mô hình nhận diện chạy thật nhưng chưa kiểm chứng trên ảnh UAV thật.
- UAV ảo trong `mo_phong/` là bản Python của logic trong `firmware/flight.h`, dùng khi không mở Wokwi.
- Vị trí, độ cao và chuyển động do mô hình trong `flight.h` tính, không phải GPS hay động lực học bay thật.
- BMP180 trên Wokwi do người dùng chỉnh tay, nên độ cao áp suất (`baroAlt`) được gửi riêng và không dùng để điều khiển.
- Nếu làm mạch thật, chân ECHO của HC-SR04 (5 V) cần cầu chia áp trước khi vào ESP32.

## Nguồn bên thứ ba

- YOLOX-Tiny (`server/mo_hinh/yolox_tiny.onnx`): Megvii, giấy phép Apache-2.0, https://github.com/Megvii-BaseDetection/YOLOX
- Mô hình người "Cesium Man": Cesium, CC BY 4.0, xem `web/public/mo-hinh/NGUON.txt`
- Bản đồ: OpenStreetMap. Thư viện 3D: three.js (MIT)
