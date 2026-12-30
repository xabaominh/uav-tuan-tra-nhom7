"""Bản Python của firmware/flight.h và firmware/protocol.h, dùng khi chạy demo không có Wokwi.

Sửa quy tắc bay ở flight.h thì phải sửa cả ở đây. tests/test_firmware.py chạy cùng một bộ
bài kiểm thử cho cả hai bản:  python tests/test_firmware.py mo_phong/sim.py
"""
import math

MET_MOI_DO = 111320.0
PIN_CAT_CANH, PIN_QUAY_VE, PIN_HA_CANH = 30, 20, 10
NGHIENG_TOI_DA = 60
VAT_CAN_CM, THOANG_CM = 50, 80
MAT_NOI_S = 10
TRANH_TOI_DA_S = 10      # tránh lâu hơn mức này thì hạ cánh tại chỗ
BAN_KINH_M, HANG_RAO_M = 2000, 2100    # điểm lộ trình xa nhất; bay xa hơn hàng rào thì tự quay về
LAI_TAY_HET_HAN_S = 1
V_TUAN_TRA, V_LAI_TAY, V_DOC = 5, 4, 2
TOI_DIEM_M = 1.5
CAO_MIN, CAO_MAX = 3, 50
SAI_SO = 1e-6           # bù sai số khi cộng dồn 0,1 giây


def kep(v, nho, lon):
    return max(nho, min(lon, v))


def tien_toi(v, dich, buoc):
    return min(v + buoc, dich) if v < dich else max(v - buoc, dich)


class ChuyenBay:
    def __init__(self, lat=21.0639, lon=105.7879):
        self.nha = (lat, lon)
        self.cos = math.cos(math.radians(lat))
        self.state = "IDLE"
        self.x = self.y = 0.0          # mét so với nơi xuất phát: x hướng đông, y hướng bắc
        self.alt = self.heading = self.speed = 0.0
        self.diem, self.wp, self.cao_dat = [], 0, 15
        self.mat_noi = self.thoang = self.da_tranh = 0.0
        self.tuoi_lenh = self.im_ang = 99.0
        self.lai = [0, 0, 0, 0]        # tiến, phải, lên, xoay
        self.huong_tranh, self.sau_tranh = 0, "PATROL"
        self.su_kien = []
        self.cam_bien = dict(battery=100, distance=400, pitch=0, roll=0, tilt=0,
                             motion=False, estop=False, link=True)

    # ---------- Vị trí ----------

    def toa_do(self, x=None, y=None):
        x, y = (self.x, self.y) if x is None else (x, y)
        return self.nha[0] + y / MET_MOI_DO, self.nha[1] + x / (MET_MOI_DO * self.cos)

    def ra_met(self, lat, lon):
        return (lon - self.nha[1]) * MET_MOI_DO * self.cos, (lat - self.nha[0]) * MET_MOI_DO

    def ngoai_pham_vi(self):
        # Đang quay về thì phải vào hẳn trong 2 km mới nhận lái tay lại, tránh báo lặp ở mép
        return math.hypot(self.x, self.y) > (BAN_KINH_M if self.state == "RTL" else HANG_RAO_M)

    # ---------- Lệnh. Trả về None nếu nhận, ngược lại là lý do từ chối ----------

    def giao_lo_trinh(self, diem, cao):
        if self.state != "IDLE":
            return "Chỉ nhận lộ trình khi UAV đang chờ"
        if not 1 <= len(diem) <= 16:
            return "Lộ trình phải có từ 1 đến 16 điểm"
        met = [self.ra_met(p["lat"], p["lon"]) for p in diem]
        if any(math.hypot(*p) > BAN_KINH_M for p in met):
            return "Có điểm cách nơi xuất phát hơn 2 km"
        self.diem, self.wp, self.cao_dat = met, 0, kep(cao, CAO_MIN, CAO_MAX)

    def lenh(self, loai, tham_so):
        pin, s = self.cam_bien["battery"], self.state
        if loai == "MANUAL":
            if s == "EMERGENCY":
                return "UAV đang ở trạng thái khẩn cấp"
            if s == "IDLE":
                return "UAV chưa cất cánh"
            if pin < PIN_QUAY_VE:
                return "Pin yếu, UAV đang tự quay về"
            if self.ngoai_pham_vi():
                return "Ra ngoài phạm vi bay, UAV đang tự quay về"
            self.state = "MANUAL"
            self.lai = [kep(tham_so.get(k, 0), -1, 1) for k in ("forward", "right", "up", "yaw")]
            self.tuoi_lenh = 0
            return
        if loai == "ESTOP":
            return self.khan_cap("Người vận hành dừng khẩn cấp")
        if loai == "RESET":
            if s != "EMERGENCY":
                return "UAV không ở trạng thái khẩn cấp"
            if self.alt > 0:
                return "UAV chưa chạm đất"
            if self.cam_bien["estop"] or self.cam_bien["tilt"] > NGHIENG_TOI_DA:
                return "Nguyên nhân khẩn cấp vẫn còn"
            self.state = "IDLE"
            return
        if s == "EMERGENCY":
            return "UAV đang ở trạng thái khẩn cấp"
        if loai == "TAKEOFF":
            if s != "IDLE":
                return "UAV đang bay"
            if pin <= PIN_CAT_CANH:
                return "Pin không đủ để cất cánh"
            if self.cam_bien["tilt"] > NGHIENG_TOI_DA:
                return "UAV đang nghiêng quá mức"
            self.wp, self.mat_noi, self.state = 0, 0, "TAKEOFF"
            return
        if s == "IDLE":
            return "UAV chưa cất cánh"
        if loai == "LAND":
            self.state = "LAND"
            return
        if loai == "RTL":
            if s == "LAND" and pin < PIN_HA_CANH:
                return "Pin quá thấp, phải hạ cánh tại chỗ"
            self.state = "RTL"
            return
        if pin < PIN_QUAY_VE:
            return "Pin yếu, UAV đang tự quay về"
        if self.ngoai_pham_vi():
            return "Ra ngoài phạm vi bay, UAV đang tự quay về"
        if loai == "START_PATROL":
            if self.wp >= len(self.diem):
                return "Không còn điểm tuần tra"
            self.state = "TAKEOFF" if self.alt < self.cao_dat - 0.5 else "PATROL"
            return
        return "Lệnh không hợp lệ"

    def xu_ly(self, duoi, d):
        """Nhận bản tin command hoặc mission, trả về bản tin ack."""
        if duoi == "mission":
            loi = self.giao_lo_trinh(d.get("points") or [], d.get("alt", 15))
        else:
            loi = self.lenh(d.get("type", ""), d.get("params") or {})
        return {"cmd_id": d.get("cmd_id"), "ok": loi is None, **({"reason": loi} if loi else {})}

    # ---------- An toàn ----------

    def bao(self, kind, level, message):
        lat, lon = self.toa_do()
        self.su_kien.append(dict(kind=kind, level=level, message=message, lat=lat, lon=lon))

    def khan_cap(self, ly_do, kind="EMERGENCY"):
        if self.state != "EMERGENCY":
            self.state = "EMERGENCY"
            self.bao(kind, "critical", ly_do)

    def kiem_tra_an_toan(self, dt):
        c = self.cam_bien
        if c["estop"]:
            self.khan_cap("Nút dừng khẩn cấp trên UAV được nhấn")
        self.mat_noi = 0 if c["link"] else self.mat_noi + dt
        if self.state in ("IDLE", "EMERGENCY"):
            return
        if c["tilt"] > NGHIENG_TOI_DA:
            return self.khan_cap("UAV nghiêng quá 60 độ, có thể đã va chạm", "CRASH")
        self.im_ang += dt
        if c["motion"]:
            if self.im_ang > 5:
                self.bao("INTRUDER", "critical", "Phát hiện người trong khu vực tuần tra")
            self.im_ang = 0
        if self.state == "LAND":
            return
        if c["battery"] < PIN_HA_CANH:
            self.bao("LOW_BATTERY", "critical", "Pin dưới 10%, UAV hạ cánh tại chỗ")
            self.state = "LAND"
            return
        if self.state == "RTL" or (self.state == "AVOID" and self.sau_tranh == "RTL"):
            return
        if c["battery"] < PIN_QUAY_VE:
            self.bao("LOW_BATTERY", "warning", "Pin dưới 20%, UAV tự quay về")
            self.state = "RTL"
        elif self.mat_noi > MAT_NOI_S:
            self.bao("LINK_LOST", "warning", "Mất kết nối quá 10 giây, UAV tự quay về")
            self.state = "RTL"
        elif self.ngoai_pham_vi():
            self.bao("GEOFENCE", "warning", "Ra ngoài phạm vi bay 2 km, UAV tự quay về")
            self.state = "RTL"

    # ---------- Chuyển động ----------

    def di(self, huong, v, dt):
        self.x += math.sin(math.radians(huong)) * v * dt
        self.y += math.cos(math.radians(huong)) * v * dt
        self.speed = v

    def bay_toi(self, x, y, dt):
        xa = math.hypot(x - self.x, y - self.y)
        if xa < TOI_DIEM_M:
            return True
        self.heading = math.degrees(math.atan2(x - self.x, y - self.y)) % 360
        self.di(self.heading, min(V_TUAN_TRA, xa / dt), dt)

    def gap_vat_can(self):
        if self.cam_bien["distance"] >= VAT_CAN_CM:
            return False
        self.sau_tranh, self.state = self.state, "AVOID"
        self.thoang = self.da_tranh = 0
        self.huong_tranh = (self.heading + 90) % 360
        self.bao("OBSTACLE", "warning", "Có vật cản phía trước, UAV đổi hướng")
        return True

    def cap_nhat(self, dt):
        self.kiem_tra_an_toan(dt)
        self.speed = 0
        s = self.state
        if s == "TAKEOFF":
            self.alt = tien_toi(self.alt, self.cao_dat, V_DOC * dt)
            if self.alt >= self.cao_dat:
                self.lai = [0] * 4
                self.state = "PATROL" if self.wp < len(self.diem) else "MANUAL"
        elif s == "PATROL":
            if not self.gap_vat_can() and self.bay_toi(*self.diem[self.wp], dt):
                self.wp += 1
                if self.wp >= len(self.diem):
                    self.bao("MISSION_DONE", "info", "Đã bay hết lộ trình, UAV quay về")
                    self.state = "RTL"
        elif s == "AVOID":
            self.thoang = self.thoang + dt if self.cam_bien["distance"] > THOANG_CM else 0
            self.da_tranh += dt
            if self.thoang >= 1 - SAI_SO:
                self.state = self.sau_tranh
            elif self.da_tranh > TRANH_TOI_DA_S + SAI_SO:
                self.bao("AVOID_TIMEOUT", "critical", "Không tránh được vật cản sau 10 giây, UAV hạ cánh tại chỗ")
                self.state = "LAND"
            else:
                self.di(self.huong_tranh, 2, dt)
        elif s == "MANUAL":
            self.tuoi_lenh += dt
            if self.tuoi_lenh > LAI_TAY_HET_HAN_S - SAI_SO:
                self.lai = [0] * 4
            tien, phai, len_, xoay = self.lai
            self.heading = (self.heading + xoay * 60 * dt) % 360
            if self.cam_bien["distance"] < VAT_CAN_CM:
                tien = min(tien, 0)
            manh = math.hypot(tien, phai)
            if manh > 0.01:
                self.di(self.heading + math.degrees(math.atan2(phai, tien)), min(manh, 1) * V_LAI_TAY, dt)
            # Đang thấp hơn 3 m (cất hoặc hạ cánh dở) thì giữ nguyên hoặc cho lên dần, không nhảy lên 3 m
            self.alt = kep(self.alt + len_ * V_DOC * dt, min(self.alt, CAO_MIN), CAO_MAX)
        elif s == "RTL":
            xa_nha = math.hypot(self.x, self.y) > TOI_DIEM_M
            if not (xa_nha and self.gap_vat_can()) and self.bay_toi(0, 0, dt):
                self.state = "LAND"
        elif s == "LAND":
            self.alt = tien_toi(self.alt, 0, V_DOC * dt)
            if self.alt <= 0:
                self.state = "IDLE"
        elif s == "EMERGENCY":
            self.alt = tien_toi(self.alt, 0, 10 * dt)

    def telemetry(self):
        lat, lon = self.toa_do()
        c = self.cam_bien
        return dict(state=self.state, lat=lat, lon=lon, alt=round(self.alt, 1), baroAlt=round(self.alt, 1),
                    heading=round(self.heading) % 360, speed=round(self.speed, 1), pitch=c["pitch"], roll=c["roll"],
                    battery=round(c["battery"]), distance=round(c["distance"]), motion=c["motion"],
                    wp=self.wp, wpCount=len(self.diem))
