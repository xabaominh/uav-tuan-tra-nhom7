"""Định vị và giữ thăng bằng: bản Python của firmware/nav.h và firmware/control.h.

Chỉ dùng số đo cảm biến (GPS, MPU6050, la bàn, áp suất). Sửa ở firmware thì phải sửa cả ở đây.
"""
import math
from dataclasses import dataclass

G = 9.81
MET_MOI_DO = 111320.0
KHOI_LUONG, LUC_MAX, CANH_TAY = 1.2, 5.886, 0.16
IXX, IZZ, MOMEN_XOAY = 0.015, 0.03, 0.016
NGHIENG_LON_NHAT = math.radians(25)
XUNG_DUNG, XUNG_CHO = 1000, 1100


def kep(v, nho, lon):
    return max(nho, min(lon, v))


def goc(a):
    return math.remainder(a, math.tau)


def rut_ngan(a, b, dai):
    n = math.hypot(a, b)
    return (a, b) if n <= dai else (a * dai / n, b * dai / n)


def doc_nmea(cau):
    """Tách một câu NMEA. Trả về danh sách trường, hoặc None nếu sai mã kiểm tra."""
    than, sao, ma = cau.strip().lstrip("$").partition("*")
    tong = 0
    for c in than.encode():
        tong ^= c
    try:
        return than.split(",") if sao and tong == int(ma, 16) else None
    except ValueError:
        return None


def do_thap_phan(s, am):
    v = float(s)
    d = int(v / 100)
    v = d + (v - d * 100) / 60
    return -v if am else v


@dataclass
class Dich:
    """Điều logic bay muốn: điểm cần bám, vận tốc và gia tốc của điểm đó, hướng mũi."""
    bat: bool = False
    giu_ngang: bool = True        # False khi mất GPS: chỉ giữ thăng bằng và độ cao
    x: float = 0
    y: float = 0
    z: float = 0
    vx: float = 0
    vy: float = 0
    vz: float = 0
    ax: float = 0
    ay: float = 0
    yaw: float = 0


class DinhVi:
    def __init__(self, lat, lon):
        self.nha, self.cos = (lat, lon), math.cos(math.radians(lat))
        self.x = self.y = self.z = self.vx = self.vy = self.vz = 0.0
        self.roll = self.pitch = self.yaw = self.p = self.q = self.r = 0.0
        self.co_gps, self.ve_tinh, self.tuoi_gps = False, 0, 99.0
        self.dang_dau = self.nam_yen = True
        self.cao_ap_suat = self.moc = self.lech_az = 0.0
        self.co_moc = False
        self.lech = [0.0, 0.0, 0.0]

    def nghieng(self):
        return math.acos(kep(math.cos(self.roll) * math.cos(self.pitch), -1, 1))

    def imu(self, ax, ay, az, gx, gy, gz, dt):
        self.tuoi_gps += dt
        if self.tuoi_gps > 1:
            self.co_gps = False
        do = (gx, gy, gz)
        if self.dang_dau and max(map(abs, do)) < 0.1:     # đang đậu yên: tự hiệu chuẩn con quay
            k = min(dt / 0.5, 1)
            self.lech = [b + (g - b) * k for b, g in zip(self.lech, do)]
        self.p, self.q, self.r = gx - self.lech[0], -(gy - self.lech[1]), -(gz - self.lech[2])

        # Bộ lọc bù: con quay cho góc tức thời, gia tốc kế kéo về từ từ để không trôi
        sr, cr, cp = math.sin(self.roll), math.cos(self.roll), max(math.cos(self.pitch), 0.1)
        w = self.q * sr + self.r * cr
        self.roll = goc(self.roll + (self.p + math.sin(self.pitch) / cp * w) * dt)
        self.pitch = kep(self.pitch + (self.q * cr - self.r * sr) * dt, -1.5, 1.5)
        self.yaw = goc(self.yaw + w / cp * dt)
        dai = math.sqrt(ax * ax + ay * ay + az * az)
        self.nam_yen = abs(dai - G) < 0.6 and abs(self.p) + abs(self.q) + abs(self.r) < 0.15
        if abs(dai - G) < 0.2 * G:
            k = dt / (0.3 if self.dang_dau else 10)
            self.roll = goc(self.roll + goc(math.atan2(ay, az) - self.roll) * k)
            self.pitch += (math.atan2(ax, math.hypot(ay, az)) - self.pitch) * k
        if self.dang_dau:
            self.vx = self.vy = self.vz = self.z = self.lech_az = 0.0
            return

        # Đổi gia tốc sang trục mặt đất rồi tích phân; GPS và áp suất sửa sai số tích lũy
        sr, cr, sp, cp = math.sin(self.roll), math.cos(self.roll), math.sin(self.pitch), math.cos(self.pitch)
        len0, phai = az * cr + ay * sr, az * sr - ay * cr
        tien = ax * cp - len0 * sp
        s, c = math.sin(self.yaw), math.cos(self.yaw)
        self.vx += (tien * s + phai * c) * dt
        self.vy += (tien * c - phai * s) * dt
        self.vz += (ax * sp + len0 * cp - G + self.lech_az) * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt

    def la_ban(self, mx, my, mz):
        sr, cr, sp, cp = math.sin(self.roll), math.cos(self.roll), math.sin(self.pitch), math.cos(self.pitch)
        hf, hr = mx * cp - (my * sr + mz * cr) * sp, mz * sr - my * cr
        self.yaw = goc(self.yaw + goc(math.atan2(-hr, hf) - self.yaw) * (0.5 if self.dang_dau else 0.05))

    def ap_suat(self, pa, dt):
        h = 44330 * (1 - (pa / 101325) ** 0.1903)
        if self.dang_dau:
            self.moc += (h - self.moc) * (min(dt / 2, 1) if self.co_moc else 1)
            self.co_moc = True
            self.cao_ap_suat = h - self.moc
            return
        self.cao_ap_suat = h - self.moc
        e = self.cao_ap_suat - self.z
        self.z += 1.5 * e * dt
        self.vz += 0.8 * e * dt
        self.lech_az += 0.1 * e * dt

    def gps(self, chu):
        """Nhận các câu NMEA của module GPS."""
        for cau in chu.splitlines():
            f = doc_nmea(cau)
            if not f:
                continue
            if f[0][2:] == "GGA":
                self.ve_tinh = int(f[7] or 0)
            elif f[0][2:] == "RMC":
                if f[2] != "A":
                    self.co_gps = False
                    continue
                lat, lon = do_thap_phan(f[3], f[4] == "S"), do_thap_phan(f[5], f[6] == "W")
                x = (lon - self.nha[1]) * MET_MOI_DO * self.cos
                y = (lat - self.nha[0]) * MET_MOI_DO
                if not self.co_gps:                       # vừa có tín hiệu: nhận luôn vị trí mới
                    self.x, self.y = x, y
                self.co_gps, self.tuoi_gps = True, 0.0
                self.x += (x - self.x) * 0.25
                self.y += (y - self.y) * 0.25
                if not self.dang_dau:
                    v, h = float(f[7]) / 1.94384, math.radians(float(f[8]))
                    self.vx += (v * math.sin(h) - self.vx) * 0.35
                    self.vy += (v * math.cos(h) - self.vy) * 0.35


class Pid:
    def __init__(self, kp, ki, kd, i_max):
        self.kp, self.ki, self.kd, self.i_max = kp, ki, kd, i_max
        self.dat_lai()

    def dat_lai(self):
        self.i, self.d, self.truoc = 0.0, 0.0, None

    def tinh(self, muon, do, dt):
        e = muon - do
        self.i = kep(self.i + e * self.ki * dt, -self.i_max, self.i_max)
        if self.truoc is None:
            self.truoc = do
        self.d += ((do - self.truoc) / dt - self.d) * 0.5
        self.truoc = do
        return self.kp * e + self.i - self.kd * self.d


class DieuKhien:
    """vị trí -> vận tốc (PI) -> góc nghiêng -> tốc độ quay (PID) -> 4 động cơ"""

    def __init__(self):
        self.pid = (Pid(8, 6, 0.15, 6), Pid(8, 6, 0.15, 6), Pid(3, 1.5, 0, 2))
        self.ix = self.iy = self.iz = 0.0

    def tinh(self, d, n, dt):
        """Trả về độ rộng xung (µs): trước trái, trước phải, sau trái, sau phải."""
        if not d.bat:
            for p in self.pid:
                p.dat_lai()
            self.ix = self.iy = self.iz = 0.0
            return [XUNG_DUNG] * 4

        ax, ay = self.ix, self.iy
        if d.giu_ngang:
            cx, cy = rut_ngan(0.9 * (d.x - n.x), 0.9 * (d.y - n.y), 2.5)
            ex, ey = d.vx + cx - n.vx, d.vy + cy - n.vy
            self.ix, self.iy = rut_ngan(self.ix + 0.5 * ex * dt, self.iy + 0.5 * ey * dt, 3.5)     # bù gió
            ax, ay = d.ax + 1.8 * ex + self.ix, d.ay + 1.8 * ey + self.iy
        ax, ay = rut_ngan(ax, ay, G * math.tan(NGHIENG_LON_NHAT))
        s, c = math.sin(n.yaw), math.cos(n.yaw)
        muon_pitch = -math.atan((ax * s + ay * c) / G)
        muon_roll = math.atan((ax * c - ay * s) / G)

        vz = kep(d.vz + 1.2 * (d.z - n.z), -2.5, 3)
        self.iz = kep(self.iz + 1.5 * (vz - n.vz) * dt, -3, 3)
        az = kep(4 * (vz - n.vz) + self.iz, -5, 5)
        moi = KHOI_LUONG * (G + az) / max(math.cos(n.roll) * math.cos(n.pitch), 0.5) / 4

        a_roll = self.pid[0].tinh(kep(3.5 * goc(muon_roll - n.roll), -3, 3), n.p, dt)
        a_pitch = self.pid[1].tinh(kep(3.5 * (muon_pitch - n.pitch), -3, 3), n.q, dt)
        a_yaw = self.pid[2].tinh(kep(2 * goc(d.yaw - n.yaw), -1, 1), n.r, dt)

        # Ưu tiên giữ thăng bằng, rồi mới tới độ cao, cuối cùng là xoay hướng
        fr = kep(a_roll * IXX / (4 * CANH_TAY), -1, 1)
        fp = kep(a_pitch * IXX / (4 * CANH_TAY), -1, 1)
        fy = kep(a_yaw * IZZ / (4 * MOMEN_XOAY), -0.8, 0.8)
        du = abs(fr) + abs(fp) + abs(fy)
        moi = kep(moi, du, LUC_MAX - du)
        luc = (moi + fr + fp - fy, moi - fr + fp + fy, moi + fr - fp + fy, moi - fr - fp - fy)
        return [int(kep(1000 + 1000 * math.sqrt(kep(f / LUC_MAX, 0, 1)), XUNG_CHO, 2000)) for f in luc]
