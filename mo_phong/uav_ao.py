"""UAV ảo: chạy logic bay của firmware và nối MQTT, thay cho mạch Wokwi khi demo trên một máy.

Dùng: python uav_ao.py <host> <port> <uav_id>
Chủ đề uav/<id>/sim nhận tình huống giả lập: {"action": "person" | "obstacle" | "low_battery" | "clear"}
"""
import json
import math
import queue
import sys
import time

import paho.mqtt.client as mqtt

from logic_bay import ChuyenBay

DT = 0.1
HAO_PIN = 0.08          # % mỗi giây khi bay
PIR_M = 6               # PIR thấy người trong bán kính này
NGUOI_CACH_M = 25       # thả người trên đường bay, cách UAV từng này mét
NHIP_S = 5              # máy chủ gửi nhịp mỗi 2 giây, im lâu hơn mức này thì coi là mất kết nối
VAT_CAN_S = 2.0         # vật cản giả lập xuất hiện trong bao lâu


class TheGioi:
    """Những gì ở quanh UAV. Từ đây suy ra số đo của các cảm biến."""

    def __init__(self, bay):
        self.bay = bay
        self.nguoi = []          # (x, y) mét
        self.het_vat_can = 0.0
        self.gio = 0.0

    def tinh_huong(self, loai):
        if loai == "person":
            self.nguoi = (self.nguoi + [self.phia_truoc(NGUOI_CACH_M)])[-5:]
        elif loai == "obstacle":
            self.het_vat_can = self.gio + VAT_CAN_S
        elif loai == "low_battery":
            self.bay.cam_bien["battery"] = 19
        elif loai == "clear":
            self.nguoi, self.het_vat_can = [], 0
            self.bay.cam_bien["battery"] = 100

    def phia_truoc(self, xa):
        """Điểm cách UAV `xa` mét, tính dọc theo đường bay còn lại."""
        b = self.bay
        x, y = b.x, b.y
        con_lai = b.diem[b.wp:] if b.state in ("IDLE", "TAKEOFF", "PATROL", "AVOID") else []
        if b.state == "RTL":
            con_lai = [(0, 0)]
        for dx, dy in con_lai:
            doan = math.hypot(dx - x, dy - y)
            if doan >= xa:
                return x + (dx - x) * xa / doan, y + (dy - y) * xa / doan
            x, y, xa = dx, dy, xa - doan
        if con_lai:
            return x, y
        h = math.radians(b.heading)
        return x + math.sin(h) * xa, y + math.cos(h) * xa

    def cap_nhat(self):
        self.gio += DT
        b, c = self.bay, self.bay.cam_bien
        if b.state not in ("IDLE", "EMERGENCY"):
            c["battery"] = max(0, c["battery"] - HAO_PIN * DT)
        c["distance"] = 35 if self.gio < self.het_vat_can else 400
        c["motion"] = any(math.hypot(x - b.x, y - b.y) < PIR_M for x, y in self.nguoi)
        # Nghiêng nhẹ theo tốc độ cho giống quadcopter đang bay
        c["pitch"] = round(-1.6 * b.speed, 1)

    def telemetry(self):
        toa_do = [self.bay.toa_do(x, y) for x, y in self.nguoi]
        return {**self.bay.telemetry(), "people": [{"lat": a, "lon": o} for a, o in toa_do]}


def main():
    host, port, uid = sys.argv[1:4]
    goc = f"uav/{uid}/"
    bay = ChuyenBay()
    the_gioi = TheGioi(bay)
    hop_thu = queue.Queue()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"uav-ao-{uid}")
    c.will_set(goc + "status", '{"online":false}', 1, True)

    def khi_noi(c, *_):
        c.subscribe([(goc + t, 1) for t in ("command", "mission", "sim", "heartbeat")])
        c.publish(goc + "status", '{"online":true}', 1, True)

    def khi_nhan(_c, _u, m):
        try:
            hop_thu.put((m.topic.rsplit("/", 1)[-1], json.loads(m.payload)))
        except ValueError:
            print("Bỏ qua bản tin không phải JSON")

    c.on_connect, c.on_message = khi_noi, khi_nhan
    c.connect(host, int(port), 30)
    c.loop_start()

    nhip = None              # lần cuối nghe thấy máy chủ
    n, ke_tiep = 0, time.monotonic()
    while True:
        while not hop_thu.empty():
            duoi, d = hop_thu.get()
            try:
                if duoi == "heartbeat":
                    nhip = time.monotonic()
                elif duoi == "sim":
                    the_gioi.tinh_huong(d.get("action"))
                else:
                    c.publish(goc + "ack", json.dumps(bay.xu_ly(duoi, d)), 1)
            except (KeyError, TypeError, AttributeError) as e:
                print(f"Bỏ qua bản tin sai định dạng: {e!r}")
        bay.cam_bien["link"] = c.is_connected() and (nhip is None or time.monotonic() - nhip < NHIP_S)
        the_gioi.cap_nhat()
        bay.cap_nhat(DT)
        for e in bay.su_kien:
            c.publish(goc + "event", json.dumps(e), 1)
        bay.su_kien.clear()
        if n % 10 == 0:
            c.publish(goc + "telemetry", json.dumps(the_gioi.telemetry()))
        n += 1
        ke_tiep += DT
        time.sleep(max(0, ke_tiep - time.monotonic()))


if __name__ == "__main__":
    main()
