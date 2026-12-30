"""Bản Python của firmware/flight.h, uav.h và protocol.h, dùng khi chạy demo không có Wokwi.

ChuyenBay quyết định bay đi đâu, dựa trên vị trí đo được. DinhVi và DieuKhien (dieu_khien.py) đọc cảm biến và lái
động cơ. ThanUav (than_uav.py) là máy bay ảo. Uav ghép tất cả lại.

Sửa quy tắc bay ở flight.h thì phải sửa cả ở đây. tests/test_firmware.py chạy cùng một bộ
bài kiểm thử cho cả hai bản:  python tests/test_firmware.py mo_phong/sim.py
"""
import math
from dataclasses import replace

from dieu_khien import MET_MOI_DO, Dich, DieuKhien, DinhVi, goc, kep
from than_uav import ThanUav

PIN_CAT_CANH, PIN_QUAY_VE, PIN_HA_CANH = 30, 20, 10
NGHIENG_TOI_DA = 60
VAT_CAN_CM, THOANG_CM = 350, 380            # thấy vật gần hơn mức đầu thì né ngay, xa hơn mức sau là thoáng
GIU_XA_CM = 200                             # không tiến lại gần vật cản hơn mức này
MAT_NOI_S = 10
TRANH_TOI_DA_S = 10      # tránh lâu hơn mức này thì hạ cánh tại chỗ
BAN_KINH_M, HANG_RAO_M = 2000, 2100    # điểm lộ trình xa nhất; bay xa hơn hàng rào thì tự quay về
LAI_TAY_HET_HAN_S = 1
V_TUAN_TRA, V_LAI_TAY, V_DOC = 2.5, 3, 2
V_CHAM_DAT = 0.7          # m/s khi hạ cánh ở dưới 3 m
TANG_TOC, HAM, HAM_TRUOC_VAT = 1.5, 3, 1     # m/s²
MAT_GPS_S = 2            # mất GPS lâu hơn mức này thì hạ cánh tại chỗ
MAT_GPS = "Mất tín hiệu GPS, UAV chỉ hạ cánh tại chỗ được"
TOI_DIEM_M = 1.5
CAO_MIN, CAO_MAX = 3, 50
SAT_DAT_M = 0.5         # lái tay mà thấp hơn mức này thì coi là đang ở sát đất (đo lệch tối đa 0,25 m)
SAT_DAT_S = 3           # ở sát đất lâu hơn mức này mà không bay lên thì hạ cánh hẳn
MUON_MS = 10000         # lệnh tới muộn hơn mức này thì bỏ
SAI_SO = 1e-6           # bù sai số khi cộng dồn 0,1 giây


class ChuyenBay:
    def __init__(self, lat=21.0639, lon=105.7879):
        self.nha = (lat, lon)
        self.cos = math.cos(math.radians(lat))
        self.state = "IDLE"
        self.x = self.y = 0.0          # vị trí đo được, mét so với nơi xuất phát: x hướng đông, y hướng bắc
        self.alt = self.heading = self.speed = 0.0
        self.cham_dat = True
        self.dich = Dich()             # điều bộ điều khiển phải bám theo
        self.mat_gps = self.dung_yen = 0.0
        self.diem, self.wp, self.cao_dat = [], 0, 15
        self.mat_noi = self.thoang = self.da_tranh = 0.0
        self.tuoi_lenh = self.im_ang = 99.0
        self.lai = [0, 0, 0, 0]        # tiến, phải, lên, xoay
        self.sat_dat = 0.0
        self.ms = 0.0                  # đồng hồ của UAV, tính từ lúc mở máy
        self.huong_tranh, self.sau_tranh = 0, "PATROL"
        self.su_kien = []
        self.cam_bien = dict(battery=100, distance=400, pitch=0, roll=0, tilt=0,
                             motion=False, estop=False, link=True,
                             gps=False, sats=0, x=0, y=0, alt=0, vx=0, vy=0, vz=0, heading=0, still=True)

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
            if not self.cam_bien["gps"]:
                return MAT_GPS
            lai = [tham_so.get(k, 0) for k in ("forward", "right", "up", "yaw")]
            if not all(map(math.isfinite, lai)):      # json của Python đọc được cả NaN, kep() biến nó thành hết cỡ
                return "Lệnh lái không hợp lệ"
            self.state = "MANUAL"
            self.lai = [kep(v, -1, 1) for v in lai]
            self.tuoi_lenh = 0
            return
        if loai == "ESTOP":
            return self.khan_cap("Người vận hành dừng khẩn cấp")
        if loai == "RESET":
            if s != "EMERGENCY":
                return "UAV không ở trạng thái khẩn cấp"
            if not self.cham_dat:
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
            c = self.cam_bien
            if not c["gps"]:
                return "Chưa có tín hiệu GPS"
            self.dich = Dich(bat=True, x=c["x"], y=c["y"], yaw=math.radians(c["heading"]))
            self.wp, self.mat_noi, self.mat_gps, self.sat_dat, self.cham_dat, self.state = 0, 0, 0, 0, False, "TAKEOFF"
            return
        if s == "IDLE":
            return "UAV chưa cất cánh"
        if loai == "LAND":
            self.state = "LAND"
            return
        if loai == "RTL":
            if s == "LAND" and pin < PIN_HA_CANH:
                return "Pin quá thấp, phải hạ cánh tại chỗ"
            if not self.cam_bien["gps"]:
                return MAT_GPS
            self.state = "RTL"
            return
        if pin < PIN_QUAY_VE:
            return "Pin yếu, UAV đang tự quay về"
        if self.ngoai_pham_vi():
            return "Ra ngoài phạm vi bay, UAV đang tự quay về"
        if not self.cam_bien["gps"]:
            return MAT_GPS
        if loai == "START_PATROL":
            if self.wp >= len(self.diem):
                return "Không còn điểm tuần tra"
            self.state = "TAKEOFF" if self.alt < self.cao_dat - 0.5 else "PATROL"
            return
        return "Lệnh không hợp lệ"

    def xu_ly(self, duoi, d):
        """Nhận bản tin command hoặc mission, trả về bản tin ack."""
        # `at` là giờ gửi tính theo đồng hồ của UAV. Giờ ở tương lai: lệnh gửi từ trước khi UAV khởi động lại.
        # Lệnh kẹt trong mạng rồi mới tới thì bỏ, trừ dừng khẩn cấp: thà dừng muộn còn hơn không dừng
        if abs(self.ms - d.get("at", self.ms)) > MUON_MS and d.get("type") != "ESTOP":
            loi = "Lệnh tới quá muộn nên UAV bỏ qua, hãy gửi lại"
        elif duoi == "mission":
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
            self.state, self.dung_yen = "EMERGENCY", 0
            self.bao(kind, "critical", ly_do)

    def kiem_tra_an_toan(self, dt):
        c = self.cam_bien
        if c["estop"]:
            self.khan_cap("Nút dừng khẩn cấp trên UAV được nhấn")
        self.mat_noi = 0 if c["link"] else self.mat_noi + dt
        self.mat_gps = 0 if c["gps"] else self.mat_gps + dt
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
        if self.mat_gps > MAT_GPS_S + SAI_SO:
            self.bao("GPS_LOST", "critical", "Mất tín hiệu GPS, UAV hạ cánh tại chỗ")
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

    def cham(self):
        self.cham_dat, self.alt, self.speed, self.dung_yen = True, 0.0, 0.0, 0

    def dan(self, vx, vy, dt):
        """Cho điểm cần bám chạy với vận tốc (vx, vy), tăng giảm từ từ vì máy bay thật không đổi vận tốc tức thì."""
        d, c = self.dich, self.cam_bien
        d.giu_ngang = c["gps"]
        if not c["gps"]:
            d.x, d.y, d.vx, d.vy, d.ax, d.ay = self.x, self.y, 0, 0, 0, 0
            return
        dx, dy = vx - d.vx, vy - d.vy
        dai = math.hypot(dx, dy)
        nhat = (HAM if self.state == "AVOID" or math.hypot(vx, vy) < math.hypot(d.vx, d.vy) else TANG_TOC) * dt
        if dai > nhat:
            dx, dy = dx * nhat / dai, dy * nhat / dai
        d.vx, d.vy, d.ax, d.ay = d.vx + dx, d.vy + dy, dx / dt, dy / dt
        d.x += d.vx * dt
        d.y += d.vy * dt
        # Gió mạnh giữ UAV lại thì điểm cần bám không được chạy quá xa; có vật cản thì không để nó kéo UAV lao tới
        ex, ey = d.x - self.x, d.y - self.y
        xa, cho_phep = math.hypot(ex, ey), 0.3 if c["distance"] < 400 else 5
        if xa > cho_phep:
            d.x, d.y = self.x + ex * cho_phep / xa, self.y + ey * cho_phep / xa

    def len_xuong(self, cao, v, dt):
        d, alt = self.dich, self.cam_bien["alt"]
        d.vz = kep((cao - d.z) / dt, -v, v)
        d.z = kep(d.z + d.vz * dt, alt - 2, alt + 2)

    def bay_toi(self, x, y, dt):
        """Quay mũi về phía điểm đến rồi mới bay, để HC-SR04 luôn nhìn về phía trước.
        Trả về (đã tới chưa, vx, vy)."""
        dx, dy = x - self.x, y - self.y
        xa = math.hypot(dx, dy)
        if xa < TOI_DIEM_M:
            return True, 0, 0
        muon, d = math.atan2(dx, dy), self.dich
        d.yaw = goc(d.yaw + kep(goc(muon - d.yaw), -dt, dt))
        if abs(goc(muon - math.radians(self.heading))) > math.radians(20):
            return False, 0, 0
        v = min(V_TUAN_TRA, math.sqrt(3 * xa), self.v_kip_dung())
        return False, dx / xa * v, dy / xa * v

    def v_kip_dung(self):
        """Tốc độ còn kịp dừng trong khoảng HC-SR04 đang thấy. Cảm biến chỉ nhìn được 4 m, trả về 400 là thoáng."""
        c = self.cam_bien["distance"]
        if c >= 400:
            return V_LAI_TAY
        con = c / 100 - GIU_XA_CM / 100 - self.speed * 0.4     # trừ quãng đường trôi trước khi kịp hãm
        return math.sqrt(2 * HAM_TRUOC_VAT * max(con, 0)) + 0.2

    def gap_vat_can(self):
        if self.cam_bien["distance"] >= VAT_CAN_CM:
            return False
        self.sau_tranh, self.state = self.state, "AVOID"
        self.thoang = self.da_tranh = 0
        self.huong_tranh = (self.heading + 90) % 360
        self.dich.x, self.dich.y = self.x, self.y        # bỏ điểm đang bám ở phía trước, kẻo nó kéo UAV vào vật cản
        self.bao("OBSTACLE", "warning", "Có vật cản phía trước, UAV đổi hướng")
        return True

    def cap_nhat(self, dt):
        c = self.cam_bien
        self.ms += dt * 1000
        self.x, self.y, self.heading = c["x"], c["y"], c["heading"]
        self.alt = 0.0 if self.cham_dat else max(c["alt"], 0)
        self.speed = 0.0 if self.cham_dat else math.hypot(c["vx"], c["vy"])
        self.kiem_tra_an_toan(dt)
        self.dich.vz = 0
        vx = vy = 0
        s = self.state
        if s == "TAKEOFF":
            self.len_xuong(self.cao_dat, V_DOC, dt)
            if self.alt >= self.cao_dat - 0.3:
                self.lai = [0] * 4
                self.state = "PATROL" if self.wp < len(self.diem) else "MANUAL"
        elif s == "PATROL":
            self.len_xuong(self.cao_dat, V_DOC, dt)
            if not self.gap_vat_can():
                toi, vx, vy = self.bay_toi(*self.diem[self.wp], dt)
                self.wp += toi
                if self.wp >= len(self.diem):
                    self.bao("MISSION_DONE", "info", "Đã bay hết lộ trình, UAV quay về")
                    self.state = "RTL"
        elif s == "AVOID":
            vx, vy = self.tranh(dt)
        elif s == "MANUAL":
            vx, vy = self.lai_tay(dt)
        elif s == "RTL":
            xa_nha = math.hypot(self.x, self.y) > TOI_DIEM_M
            if xa_nha and self.dich.z < CAO_MIN:
                self.len_xuong(CAO_MIN, V_DOC, dt)
            du_cao = self.alt >= CAO_MIN - 0.5            # lên đủ độ cao bay rồi mới đi ngang
            if not xa_nha or (du_cao and not self.gap_vat_can()):
                toi, vx, vy = self.bay_toi(0, 0, dt)
                if toi:
                    self.dich.x = self.dich.y = 0         # hạ đúng điểm xuất phát
                    self.state = "LAND"
        elif s == "LAND":
            self.ha_canh(dt)

        if self.state in ("IDLE", "EMERGENCY"):
            self.dich = Dich()                            # tắt động cơ
            if not self.cham_dat:
                self.dung_yen = self.dung_yen + dt if c["still"] else 0
                if self.dung_yen > 0.8:                   # động cơ đã tắt mà không rơi nữa là đã nằm trên đất
                    self.cham()
            return
        self.dan(vx, vy, dt)

    def tranh(self, dt):
        """Dạt ngang sang phải tới khi phía trước thoáng đủ 1 giây, đang quá gần vật thì vừa dạt vừa lùi. Quá lâu thì hạ cánh."""
        self.thoang = self.thoang + dt if self.cam_bien["distance"] > THOANG_CM else 0
        if self.thoang >= 1 - SAI_SO:
            self.state = self.sau_tranh
            return 0, 0
        self.da_tranh += dt
        if self.da_tranh > TRANH_TOI_DA_S + SAI_SO:
            self.bao("AVOID_TIMEOUT", "critical", "Không tránh được vật cản sau 10 giây, UAV hạ cánh tại chỗ")
            self.state = "LAND"
            return 0, 0
        h = math.radians(self.huong_tranh)
        lui = kep((GIU_XA_CM - self.cam_bien["distance"]) / 100, 0, 1)
        return 2 * math.sin(h) + lui * math.cos(h), 2 * math.cos(h) - lui * math.sin(h)

    def ha_canh(self, dt):
        c = self.cam_bien
        self.len_xuong(c["alt"] - 2, V_DOC if c["alt"] > 3 else V_CHAM_DAT, dt)
        # Đã ra lệnh xuống thấp hơn hẳn mà máy bay không xuống nữa: chân đã chạm đất
        ket = c["vz"] > -0.25 and c["alt"] - self.dich.z > 1 and c["alt"] < 3
        self.dung_yen = self.dung_yen + dt if ket else 0
        if self.dung_yen > 0.7:
            self.cham()
            self.state = "IDLE"

    def lai_tay(self, dt):
        self.tuoi_lenh += dt
        if self.tuoi_lenh > LAI_TAY_HET_HAN_S - SAI_SO:
            self.lai = [0] * 4
        tien, phai, len_, xoay = self.lai
        # Nhận lái tay lúc chưa rời đất hoặc vừa chạm đất mà không bay lên: hạ cánh hẳn, kẻo động cơ cứ quay
        self.sat_dat = self.sat_dat + dt if self.alt < SAT_DAT_M and len_ <= 0 else 0
        if self.sat_dat > SAT_DAT_S + SAI_SO:
            self.state = "LAND"
            self.ha_canh(dt)
            return 0, 0
        d = self.dich
        d.yaw = goc(d.yaw + xoay * math.radians(60) * dt)
        # Đang thấp hơn 3 m (cất hoặc hạ cánh dở) thì giữ nguyên hoặc cho lên dần, không nhảy lên 3 m
        self.len_xuong(kep(d.z + len_ * V_DOC * dt, min(d.z, CAO_MIN), CAO_MAX), V_DOC, dt)
        if self.cam_bien["distance"] < GIU_XA_CM:         # chặn tiến khi có vật cản
            tien = min(tien, 0)
        tien = min(tien, self.v_kip_dung() / V_LAI_TAY)
        manh = math.hypot(tien, phai)
        if manh <= 0.01:
            return 0, 0
        h, v = math.radians(self.heading) + math.atan2(phai, tien), min(manh, 1) * V_LAI_TAY
        return v * math.sin(h), v * math.cos(h)

    def telemetry(self):
        lat, lon = self.toa_do()
        c = self.cam_bien
        return dict(state=self.state, lat=lat, lon=lon, alt=round(self.alt, 1),
                    heading=round(self.heading) % 360, speed=round(self.speed, 1), pitch=round(c["pitch"], 1), roll=round(c["roll"], 1),
                    battery=round(c["battery"]), distance=round(c["distance"]), motion=c["motion"],
                    gps=c["gps"], sats=c["sats"],
                    wp=self.wp, wpCount=len(self.diem), ms=round(self.ms))


class Uav:
    """Một chu kỳ 20 ms: thân bay một bước, đọc cảm biến, định vị, logic bay (mỗi 5 chu kỳ), điều khiển động cơ."""

    DT = 0.02

    def __init__(self, lat=21.0639, lon=105.7879):
        self.bay = ChuyenBay(lat, lon)
        self.than = ThanUav(lat, lon)
        self.dinh_vi = DinhVi(lat, lon)
        self.dieu_khien = DieuKhien()
        self.xung = [1000] * 4
        self.n = 0

    def buoc(self):
        b, t, v, dt = self.bay, self.than, self.dinh_vi, self.DT
        t.cap_nhat(self.xung, dt)
        self.n += 1
        if self.n % 10 == 0:
            v.gps(t.gps())
        v.dang_dau = b.cham_dat
        v.imu(*t.imu(), dt)
        if self.n % 5 == 0:
            v.la_ban(*t.la_ban())
        if self.n % 2 == 0:
            v.ap_suat(t.ap_suat(), 2 * dt)
        if self.n % 5 == 0:
            do = math.degrees
            b.cam_bien.update(gps=v.co_gps, sats=v.ve_tinh, x=v.x, y=v.y, alt=v.z, vx=v.vx, vy=v.vy, vz=v.vz,
                              heading=do(v.yaw) % 360, roll=do(v.roll), pitch=do(v.pitch), tilt=do(v.nghieng()),
                              still=v.nam_yen)
            b.cap_nhat(5 * dt)
        # Logic bay chạy thưa hơn, nên ở giữa hai lần thì điểm cần bám tự chạy tiếp theo vận tốc của nó
        d, tre = b.dich, self.n % 5 * dt
        d = replace(d, x=d.x + d.vx * tre, y=d.y + d.vy * tre, z=d.z + d.vz * tre)
        self.xung = self.dieu_khien.tinh(d, v, dt)

    def telemetry(self):
        return {**self.bay.telemetry(), "baroAlt": round(self.dinh_vi.cao_ap_suat, 1)}
