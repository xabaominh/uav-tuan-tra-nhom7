# API giữa máy chủ và app/desktop (v1, máy chủ đã làm theo)

Tất cả là JSON. Trừ đăng nhập, mọi yêu cầu có header `Authorization: Bearer <token>`.

| Phương thức | Đường dẫn | Gửi | Nhận |
|---|---|---|---|
| POST | /api/login | `{username, password}` | `{token, username}`; sai thì 401 |
| GET | /api/uavs | | `[{id, name, online}]` |
| GET | /api/uavs/{id}/state | | một bản tin telemetry như dưới, thêm `online` |
| POST | /api/uavs/{id}/command | `{type, params}` | `{cmd_id}` |
| GET | /api/missions | | `[{id, name, points: [{lat, lon}]}]` |
| POST | /api/uavs/{id}/mission | `{mission_id}` | `{ok: true, cmd_id}` |
| GET | /api/alerts?limit=50 | | `[alert]`, mới nhất trước |
| POST | /api/alerts/{id}/ack | | `{ok: true}` |
| WS | /ws?token=... | | luồng tin dưới đây |

## Tin WebSocket: `{type, uav, data}`

- `telemetry`: `{ts, lat, lon, alt, roll, pitch, heading, speed, battery, distance, state, baroAlt, gps, sats, motion, wp, wpCount}`. `ts` là giây Unix, `alt` mét, góc độ, `battery` 0-100, `distance` cm. `gps` là true khi có tín hiệu, `sats` là số vệ tinh.
- `alert`: `{id, ts, kind, level, lat, lon, message, acked}`. `kind`: INTRUDER, OBSTACLE, LOW_BATTERY, CRASH, LINK_LOST, EMERGENCY, MISSION_DONE, GPS_LOST, AVOID_TIMEOUT, GEOFENCE. `level`: info, warning, critical.
- `status`: `{online}`
- `ack`: `{cmd_id, ok, reason}`
- `mission`: `{id, name, points}`, lộ trình UAV vừa nhận, có thể do phần mềm khác giao.
- `alert_acked`: `{id}`, cảnh báo vừa được đánh dấu đã xử lý, có thể ở phần mềm khác.

`state`: IDLE, TAKEOFF, PATROL, AVOID, MANUAL, RTL, LAND, EMERGENCY.

## Lệnh (`type`)

- `TAKEOFF`, `START_PATROL`, `RTL`, `LAND`, `ESTOP`, `RESET` (từ EMERGENCY về IDLE): `params` rỗng.
- `MANUAL`: `{forward, right, up, yaw}`, mỗi giá trị -1..1. Desktop gửi 5 lần/giây khi giữ phím và gửi toàn 0 khi nhả.

## Bổ sung của máy chủ

- Lỗi trả về `{detail}`: 401 chưa đăng nhập, 404 không có, 409 UAV mất kết nối, 422 dữ liệu sai, 423 người khác đang lái (quyền lái giữ 5 giây sau lệnh MANUAL cuối).
- Kết quả thật của lệnh và của việc giao lộ trình đến qua tin `ack`. Khi `ok` là false, hiện `reason`.
- Lộ trình chỉ được nhận khi UAV ở IDLE, từ 1 đến 16 điểm, mỗi điểm cách nơi xuất phát tối đa 2 km.
- MANUAL tự chuyển UAV sang lái tay. Sau 1 giây không có lệnh mới, UAV đứng yên. Ở dưới 0,5 m quá 3 giây mà không bay lên thì UAV hạ cánh hẳn và tắt động cơ.
- Lệnh hay lộ trình bị kẹt trong mạng, tới UAV muộn hơn 10 giây thì UAV bỏ và trả `ok: false`. Riêng `ESTOP` luôn được làm.
- Đổi `ADMIN_PASS` rồi mở lại máy chủ thì mọi phiên cũ hết hiệu lực, phải đăng nhập lại.
- Phiên hết hạn thì `/ws` bị từ chối mà không rõ lý do. Khi không nối được, máy khách gọi `GET /api/uavs`: 401 là phải đăng nhập lại, còn lại thì cứ nối tiếp.
- Máy khách nhận tin quá chậm thì máy chủ đóng `/ws` (mã 1013). Mỗi lần nối lại, máy khách phải tải lại trạng thái và cảnh báo vì có thể đã bỏ lỡ tin.
- LOW_BATTERY là `warning` khi pin dưới 20%, `critical` khi dưới 10%.

| Phương thức | Đường dẫn | Gửi | Nhận |
|---|---|---|---|
| POST | /api/logout | | `{ok: true}` |
| POST | /api/missions | `{name, alt, points}` | `{id}` |
| DELETE | /api/missions/{id} | | `{ok: true}` |
| GET | /api/flights | | `[{id, started, ended, max_alt, min_battery, samples}]` |
| GET | /api/flights/{id}/track | | `[telemetry]` theo thời gian |
| GET | /api/commands?limit=50 | | `[{id, ts, type, ok, reason}]` |

## Camera

| Phương thức | Đường dẫn | Nội dung |
|---|---|---|
| WS | /ws/camera?token=... | Máy chủ gửi, mỗi tin nhị phân là một ảnh JPEG |
| WS | /ws/camera/in?token=...&source=...&force=0 | Nguồn gửi lên, mỗi tin nhị phân là một ảnh JPEG, tối đa 500 kB, không có trả lời |
| GET | /api/alerts/{id}/snapshot | Ảnh JPEG lúc phát hiện người, cần header Authorization; không có thì 404 |

- `source`: `3d` (camera ảo trên website), `webots`, `webcam`, `video`. Website gửi ảnh 640x480, 10 ảnh/giây.
- Mỗi lúc chỉ một nguồn. Đang có nguồn khác hoặc token sai thì kết nối bị từ chối (HTTP 403). `force=1` thì giành quyền phát, nguồn cũ bị đóng với mã 4409.
- Tin mới trên `/ws`: `camera` `{on, source, detector}` và `detection` `{boxes: [[x, y, rộng, cao, điểm]]}`, tọa độ theo tỉ lệ 0..1 của ảnh.
- `alert` có thêm `source` (`pir`, `camera`, `pir+camera` hoặc null) và `snapshot` (true khi có ảnh). PIR và camera cùng thấy người trong 30 giây thì chỉ là một cảnh báo, máy chủ gửi lại `alert` cùng `id` để cập nhật.
- Camera chỉ tạo cảnh báo khi UAV đang bay.

## UAV ảo

- `GET /api/uavs` có thêm `sim`: true khi máy chủ chạy với UAV ảo (`CHAY-DEMO.bat`).
- `POST /api/uavs/{id}/sim` `{action}`: `person`, `obstacle`, `low_battery`, `wind` (gió 8 m/s), `gps_lost`, `clear`. Không chạy với UAV ảo thì 409.
- Telemetry của UAV ảo có thêm `people: [{lat, lon}]` và `obstacle: {lat, lon}` hoặc null.
- `GET /api/uavs/{id}/state` có thêm `mission`: lộ trình UAV đã nhận gần nhất, hoặc null khi UAV không còn giữ lộ trình nào (telemetry có `wpCount` bằng 0, như sau khi UAV khởi động lại).
