# UAV tuần tra thông minh - nhóm 7

| Thư mục | Nội dung |
|---|---|
| `firmware/` | Mạch Wokwi (`diagram.json`), firmware ESP32 và hai khối mô phỏng tự viết: GPS, thân UAV |
| `server/` | Máy chủ FastAPI, SQLite, cầu nối MQTT |
| `server-java/` | Máy chủ viết lại bằng Java 21 và Spring Boot, cùng API và dùng chung dữ liệu với `server/` |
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
5. Bấm **Gió mạnh 8 m/s** để thấy UAV tự nghiêng chống gió, **Mất sóng GPS** để thấy UAV hạ cánh tại chỗ. **Xóa tình huống** đưa mọi thứ về bình thường.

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
3. Bấm mũi tên cạnh tên tệp, chọn **New file** để thêm mọi tệp còn lại trong `firmware/`, giữ đúng tên, rồi dán nội dung:
   - Firmware: `config.h`, `protocol.h`, `flight.h`, `control.h`, `nav.h`, `sensors.h`, `uav.h`, `libraries.txt`
   - Khối GPS: `gps-neo6m.chip.json`, `gps-neo6m.chip.c`
   - Khối thân UAV: `than-uav.chip.json`, `than-uav.chip.c`
4. Bấm nút chạy. Serial Monitor phải hiện `MQTT da ket noi`, LED xanh sáng, và sau vài giây các dòng `GPS OK` kèm vị trí, độ cao, góc nghiêng, mức ga bốn động cơ.

Thay đổi khi đang chạy, bấm vào từng khối:

- **Thân UAV + MPU6050**: tốc độ gió, hướng gió, dùng tay làm nghiêng.
- **GPS NEO-6M**: kéo thanh sang 1 để mất sóng.
- PIR (có người), HC-SR04 (khoảng cách), biến trở (pin), nút đỏ (dừng khẩn cấp; giữ Ctrl khi bấm để nút được nhấn giữ).

### UAV biết mình ở đâu và giữ thăng bằng thế nào

```
mức ga 4 động cơ -> khối thân UAV (lực, gió, quán tính) -> MPU6050, HMC5883L, BMP180, GPS (có nhiễu)
        ^                                                              |
        +---- PID (control.h) <- logic bay (flight.h) <- ước lượng (nav.h) <----+
```

- Firmware không biết vị trí thật. Nó chỉ đọc cảm biến qua I2C và câu NMEA (GGA, RMC) của GPS qua UART, giống khi nối với mô-đun thật.
- `nav.h` trộn con quay với gia tốc kế để ra góc nghiêng, trộn GPS, BMP180 và gia tốc để ra vị trí, độ cao, vận tốc.
- `control.h` chạy 50 lần mỗi giây: vị trí, vận tốc, góc nghiêng, tốc độ xoay, rồi chia ga cho bốn động cơ. Đặt hệ số PID tốc độ xoay bằng 0 thì UAV lật ngay khi cất cánh.
- Chưa có GPS thì không cho cất cánh. Mất GPS quá 2 giây khi đang bay thì hạ cánh tại chỗ.
- Tốc độ tuần tra 2,5 m/s, lái tay 3 m/s. HC-SR04 thấy vật dưới 3,5 m thì né sang phải ngay, còn dưới 2 m thì vừa né vừa lùi, trên 3,8 m thì bay tiếp.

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

### Dùng máy chủ Java

`server-java/` làm được mọi việc của `server/`. Website, app, desktop và UAV không phải sửa gì. Hai bản dùng chung `.env`, `uav.db`, ảnh cảnh báo và mô hình nhận diện trong `server/`, nên đổi qua lại không mất dữ liệu và không phải đăng nhập lại.

```
python chay.py --java            thay cho CHAY-DEMO.bat
python chay.py --java --wokwi    thay cho CHAY-WOKWI.bat
```

- Cần **JDK 21** trở lên, ngoài Python. `chay.py` tự tìm JDK có sẵn trong `JAVA_HOME`, `PATH` và các thư mục hay cài, ưu tiên bản 21. Máy chưa có thì cài [Temurin JDK 21](https://adoptium.net/temurin/releases/?version=21).
- Lần đầu cần mạng để tải thư viện và dựng `server-java/target/uav-server.jar`, mất vài phút. Sửa mã Java thì lần chạy sau tự dựng lại.
- **Đừng mở hai máy chủ cùng lúc.** Cả hai sẽ ghi vào cùng một tệp dữ liệu và cùng nghe một UAV.
- Cửa sổ đen báo "Không bật được nhận diện người" kèm "thư viện C++ quá cũ" thì cài JDK 21 bản mới nhất rồi chạy lại. Oracle JDK 23.0.2 bị lỗi này. Các phần khác không bị ảnh hưởng.
- Điện thoại không kết nối được thì cho phép Java qua tường lửa Windows.
- Chạy từ IntelliJ: mở `server-java/`, chọn JDK 21, chạy lớp `UavServer`. Cần có `server/.env` trước.

Mã nằm trong `server-java/src/main/java/vn/nhom7/uav/`, chia theo lớp:

| Gói | Việc |
|---|---|
| `controller/` | Nhận yêu cầu REST, gọi service, trả kết quả |
| `service/`, `service/impl/` | Interface và phần xử lý |
| `repository/` | Toàn bộ câu SQL, và phần mở tệp SQLite |
| `entity/` | Dữ liệu: lộ trình, chuyến bay, telemetry, cảnh báo, lệnh, phiên |
| `config/`, `exception/`, `schedule/` | Cấu hình web và kiểm tra đăng nhập, lỗi trả về, việc chạy mỗi 2 giây |
| `mqtt/`, `ws/`, `camera/` | Kết nối với UAV, WebSocket với phần mềm, luồng camera và nhận diện người |

## 3. Đổi sang broker riêng

Mặc định dùng broker công cộng `broker.hivemq.com` để chạy thử ngay. Broker này không có mật khẩu, nên trước khi nộp nên đổi sang HiveMQ Cloud: tạo cluster và tài khoản, sau đó sửa cả hai nơi:

- `firmware/config.h`: `MQTT_TLS 1`, `MQTT_PORT 8883`, `MQTT_HOST`, `MQTT_USER`, `MQTT_PASS`
- `server/.env`: `MQTT_TLS=1`, `MQTT_PORT=8883` và ba mục tương ứng

## 4. Kiểm thử logic bay

33 bài thử bay: cất cánh, tuần tra, gió, tránh vật cản, mất GPS, mất kết nối, pin yếu và các tình huống khẩn cấp. Bản C++ chạy chính firmware nối với chính mã của hai khối mô phỏng, chỉ thay phần giao tiếp Wokwi bằng `tests/wokwi/wokwi-api.h`.

Cần `gcc`, `g++` và mã nguồn thư viện ArduinoJson 7:

```
gcc -Itests/wokwi -O2 -Dchip_init=than_uav_init -c firmware/than-uav.chip.c -o than.o
gcc -Itests/wokwi -O2 -Dchip_init=gps_init -c firmware/gps-neo6m.chip.c -o gps.o
g++ -std=c++17 -O2 -I<ArduinoJson>/src tests/sim.cpp than.o gps.o -o sim
python tests/test_firmware.py ./sim
```

Kiểm thử bản Python dùng cho UAV ảo, không cần cài gì: `python tests/test_firmware.py mo_phong/sim.py`

Kiểm thử việc giữ cảnh báo của firmware khi mất mạng, không cần thư viện: `g++ -std=gnu++17 tests/test_canh_bao.cpp -o canh_bao` rồi chạy `./canh_bao`

Kiểm thử máy chủ, cần thư viện trong `server/requirements.txt`: `python tests/test_may_chu.py`

Kiểm thử hợp đồng: cùng một bộ bài chạy với từng bản máy chủ từ bên ngoài, qua HTTP, WebSocket và MQTT trên máy này. Cần thư viện Python của `server/` và `mo_phong/`; chạy với `java` thì phải dựng máy chủ Java trước:

```
python tests/test_hop_dong.py python
python tests/test_hop_dong.py java
```

Kiểm thử bên trong máy chủ Java, cần JDK 21: vào `server-java/`, chạy `mvnw.cmd verify`. Lệnh này cũng dựng máy chủ.

Kiểm thử phần nối máy chủ của website, cần Node.js: `node --test tests/test_web.mjs`

Kiểm thử máy chủ giả, không cần cài gì: `python tests/test_may_chu_gia.py`

Kiểm thử phần cài thư viện và phần chạy máy chủ Java của `chay.py`, không cần cài gì và không cần mạng: `python tests/test_chay.py`

## Giới hạn cần nêu trong báo cáo

- Hình camera là ảnh mô phỏng 3D, không phải từ camera nối với ESP32. Nhà, cây, đường trong cảnh là minh họa, không phải địa hình thật. Mô hình nhận diện chạy thật nhưng chưa kiểm chứng trên ảnh UAV thật.
- UAV ảo trong `mo_phong/` là bản Python của firmware và của hai khối mô phỏng, dùng khi không mở Wokwi.
- GPS, cảm biến và lực bay đều là mô phỏng. Thông số thân UAV (1,2 kg, lực đẩy, sức cản) là giả định, hệ số PID chỉnh cho đúng thân này, chưa bay trên máy bay thật.
- Khối GPS, thân UAV trên Wokwi do nhóm viết (Custom Chip), vì Wokwi không có sẵn GPS, và MPU6050 có sẵn không tự nghiêng theo động cơ. Tên khối theo linh kiện thật, nhưng chỉ làm phần thanh ghi và câu NMEA mà firmware dùng.
- Tránh vật cản chỉ là lách sang phải, dùng một cảm biến siêu âm phía trước. Trong mô phỏng, UAV bắt đầu né khi còn cách vật khoảng 3 m, chỗ gần nhất còn khoảng 1,3 m, kể cả khi gió 8 m/s.
- Nếu làm mạch thật, chân ECHO của HC-SR04 (5 V) cần cầu chia áp trước khi vào ESP32.

## Nguồn bên thứ ba

- YOLOX-Tiny (`server/mo_hinh/yolox_tiny.onnx`): Megvii, giấy phép Apache-2.0, https://github.com/Megvii-BaseDetection/YOLOX
- Mô hình người "Cesium Man": Cesium, CC BY 4.0, xem `web/public/mo-hinh/NGUON.txt`
- Bản đồ: OpenStreetMap. Thư viện 3D: three.js (MIT)
