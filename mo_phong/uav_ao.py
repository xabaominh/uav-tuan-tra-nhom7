"""UAV ảo: chạy cùng cách bay với firmware và nối MQTT, thay cho mạch Wokwi khi demo trên một máy.

Dùng: python uav_ao.py <host> <port> <uav_id>
Chủ đề uav/<id>/sim nhận tình huống giả lập: {"action": "person" | "obstacle" | "low_battery" |
"wind" | "gps_lost" | "clear"}
"""
import json
import math
import queue
import sys
import time

import paho.mqtt.client as mqtt

from logic_bay import Uav

DT = 0.1
HAO_PIN = 0.08          # % mỗi giây khi bay
PIR_M = 6               # PIR thấy người trong bán kính này
NGUOI_CACH_M = 25       # thả người trên đường bay, cách UAV từng này mét
NHIP_S = 5              # máy chủ gửi nhịp mỗi 2 giây, im lâu hơn mức này thì coi là mất kết nối
VAT_CAN_CACH_M = 12     # vật cản giả lập đặt trên đường bay, cách UAV từng này mét
VAT_CAN_BAN_KINH = 1.0  # m
CHUM_SONAR = math.tan(math.radians(7.5))    # HC-SR04 thấy vật lệch tới khoảng 7,5 độ mỗi bên
VAT_CAN_S = 30          # sau từng này giây thì cất vật cản đi
GIO_MANH = 8            # m/s


class TheGioi:
    """Những gì ở quanh UAV. Từ đây suy ra số đo của các cảm biến."""

    def __init__(self, uav):
        self.uav, self.bay, self.than = uav, uav.bay, uav.than
        self.nguoi = []          # (x, y) mét
        self.vat_can = None      # (x, y) mét
        self.het_vat_can = 0.0
        self.gio = 0.0           # giây đã trôi qua

    def tinh_huong(self, loai):
        if loai == "person":
            self.nguoi = (self.nguoi + [self.phia_truoc(NGUOI_CACH_M)])[-5:]
        elif loai == "obstacle":
            self.vat_can, self.het_vat_can = self.phia_truoc(VAT_CAN_CACH_M), self.gio + VAT_CAN_S
        elif loai == "low_battery":
            self.bay.cam_bien["battery"] = 19
        elif loai == "wind":
            self.than.gio = GIO_MANH
        elif loai == "gps_lost":
            self.than.mat_gps = True
        elif loai == "clear":
            self.nguoi, self.vat_can = [], None
            self.than.gio, self.than.mat_gps = 0, False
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
        if self.gio > self.het_vat_can:
            self.vat_can = None
        c["distance"] = self.khoang_cach()
        c["motion"] = any(math.hypot(x - self.than.x, y - self.than.y) < PIR_M for x, y in self.nguoi)

    def khoang_cach(self):
        """HC-SR04 nhìn thẳng theo hướng mũi, xa nhất 4 m."""
        if not self.vat_can:
            return 400
        dx, dy, h = self.vat_can[0] - self.than.x, self.vat_can[1] - self.than.y, self.than.yaw
        truoc = dx * math.sin(h) + dy * math.cos(h)
        lech = abs(dx * math.cos(h) - dy * math.sin(h))
        if truoc <= 0 or lech > VAT_CAN_BAN_KINH + truoc * CHUM_SONAR:
            return 400
        return max(2, min(400, (math.hypot(dx, dy) - VAT_CAN_BAN_KINH) * 100))

    def telemetry(self):
        toa_do = [self.bay.toa_do(x, y) for x, y in self.nguoi]
        vat = self.bay.toa_do(*self.vat_can) if self.vat_can else None
        return {**self.uav.telemetry(), "people": [{"lat": a, "lon": o} for a, o in toa_do],
                "obstacle": vat and {"lat": vat[0], "lon": vat[1]}}


def main():
    host, port, uid = sys.argv[1:4]
    goc = f"uav/{uid}/"
    uav = Uav()
    bay = uav.bay
    the_gioi = TheGioi(uav)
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
        for _ in range(round(DT / uav.DT)):
            uav.buoc()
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
