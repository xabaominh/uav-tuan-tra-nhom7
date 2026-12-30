"""Thân UAV ảo: động cơ, lực, gió, quán tính và số đo cảm biến có nhiễu.

Bản Python của firmware/than-uav.chip.c và firmware/gps-neo6m.chip.c. Phần điều khiển không được đọc vị trí thật ở đây,
chỉ nhận số đo từ imu(), la_ban(), ap_suat() và câu NMEA từ gps().
Trục: x đông, y bắc, z lên. roll > 0 nghiêng phải, pitch > 0 ngửa mũi, yaw thuận chiều kim đồng hồ từ hướng bắc.
"""
import math
import random

G = 9.81
KHOI_LUONG, LUC_MAX = 1.2, 5.886          # kg, N mỗi động cơ
CANH_TAY = 0.16                           # m
IXX, IZZ, MOMEN_XOAY = 0.015, 0.03, 0.016
CAN_GIO = 0.25                            # lực cản / khối lượng, 1/s
TRE_DONG_CO = 0.03                        # s
HE_SO_DONG_CO = (1.0, 0.97, 1.02, 0.99)   # động cơ thật không đều nhau
LECH_CON_QUAY = (1.2, -0.8, 0.5)          # độ/s, bộ định vị phải tự hiệu chuẩn
MET_MOI_DO = 111320.0
BUOC = 0.005


def kep(v, nho, lon):
    return max(nho, min(lon, v))


def cau_nmea(than):
    tong = 0
    for c in than.encode():
        tong ^= c
    return f"${than}*{tong:02X}\r\n"


def do_phut(do, rong):
    """Độ sang dạng ddmm.mmmmm của NMEA."""
    n = round(do * 60 * 100000)
    return f"{n // 6000000:0{rong}d}{n // 100000 % 60:02d}.{n % 100000:05d}"


class ThanUav:
    def __init__(self, lat, lon, hat_giong=7):
        self.nha, self.cos = (lat, lon), math.cos(math.radians(lat))
        self.ngau_nhien = random.Random(hat_giong)
        self.x = self.y = self.z = self.vx = self.vy = self.vz = 0.0
        self.roll = self.pitch = self.yaw = self.p = self.q = self.r = 0.0
        self.ga = [0.0] * 4
        self.giat_x = self.giat_y = self.nhieu_roll = self.nhieu_pitch = 0.0
        self.luc = (0.0, 0.0, G)          # lực riêng theo trục mũi, phải, lên: thứ gia tốc kế đo được
        self.gio, self.huong_gio, self.nghieng, self.mat_gps = 0.0, 90.0, 0.0, False
        self.lech_gps = [0.0, 0.0]
        self.cho_gps = self.n_gps = 0

    def nhieu(self, do_lech):
        return self.ngau_nhien.gauss(0, do_lech)

    def cap_nhat(self, xung, dt):
        """Chạy dt giây với độ rộng xung (µs) của 4 động cơ."""
        lenh = [kep((us - 1000) / 1000, 0, 1) for us in xung]
        for _ in range(round(dt / BUOC)):
            self.buoc(lenh, BUOC)

    def buoc(self, lenh, dt):
        t = []
        for i in range(4):
            self.ga[i] += (lenh[i] - self.ga[i]) * dt / TRE_DONG_CO
            t.append(LUC_MAX * HE_SO_DONG_CO[i] * self.ga[i] ** 2)
        k = dt / 1.5
        s = math.sqrt(2 * k)
        self.giat_x += -self.giat_x * k + self.nhieu(0.2 * self.gio) * s
        self.giat_y += -self.giat_y * k + self.nhieu(0.2 * self.gio) * s
        self.nhieu_roll += -self.nhieu_roll * k + self.nhieu(0.3 + 0.1 * self.gio) * s
        self.nhieu_pitch += -self.nhieu_pitch * k + self.nhieu(0.3 + 0.1 * self.gio) * s

        sr, cr, sp, cp = math.sin(self.roll), math.cos(self.roll), math.sin(self.pitch), math.cos(self.pitch)
        sy, cy = math.sin(self.yaw), math.cos(self.yaw)
        mui = (sy * cp, cy * cp, sp)
        l0 = (-sp * sy, -sp * cy, cp)
        phai = (cr * cy - sr * l0[0], -cr * sy - sr * l0[1], -sr * l0[2])
        len_ = (cr * l0[0] + sr * cy, cr * l0[1] - sr * sy, cr * l0[2])

        a = sum(t) / KHOI_LUONG
        h = math.radians(self.huong_gio)
        ax = a * len_[0] - CAN_GIO * (self.vx - self.gio * math.sin(h) - self.giat_x)
        ay = a * len_[1] - CAN_GIO * (self.vy - self.gio * math.cos(h) - self.giat_y)
        az = a * len_[2] - CAN_GIO * self.vz - G
        giu = math.radians(self.nghieng)
        if self.z <= 0 and self.vz <= 0 and az <= 0:      # đứng trên mặt đất
            ax = ay = az = 0.0
            self.z = self.vx = self.vy = self.vz = self.p = self.q = self.r = 0.0
            if giu <= 0:
                self.roll *= 1 - 10 * dt
                self.pitch *= 1 - 10 * dt
        else:
            self.p += ((t[0] + t[2] - t[1] - t[3]) * CANH_TAY / IXX + self.nhieu_roll - 0.5 * self.p) * dt
            self.q += ((t[0] + t[1] - t[2] - t[3]) * CANH_TAY / IXX + self.nhieu_pitch - 0.5 * self.q) * dt
            self.r += ((t[1] + t[2] - t[0] - t[3]) * MOMEN_XOAY / IZZ - 0.5 * self.r) * dt
        if giu > 0:                                       # có tay giữ: nghiêng dần tới góc đã chỉnh
            self.p, self.q, self.r = kep((giu - self.roll) * 20, -5, 5), -self.pitch * 5, 0.0
        rieng = (ax, ay, az + G)
        self.luc = tuple(sum(u * v for u, v in zip(rieng, truc)) for truc in (mui, phai, len_))

        self.vx += ax * dt
        self.vy += ay * dt
        self.vz += az * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        if self.z < 0:
            self.z = self.vz = 0.0
        cpat = max(cp, 0.1)
        w = self.q * sr + self.r * cr
        self.roll = math.remainder(self.roll + (self.p + sp / cpat * w) * dt, math.tau)
        self.pitch = kep(self.pitch + (self.q * cr - self.r * sr) * dt, -1.5, 1.5)
        self.yaw = math.remainder(self.yaw + w / cpat * dt, math.tau)

    # ---------- Số đo cảm biến ----------

    def imu(self):
        """MPU6050: gia tốc (m/s²) và tốc độ góc (rad/s), trục X về mũi, Y sang trái, Z lên trên."""
        f, r, u = self.luc
        quay = (self.p, -self.q, -self.r)
        return (f + self.nhieu(0.05), -r + self.nhieu(0.05), u + self.nhieu(0.05),
                *(v + math.radians(b + self.nhieu(0.1)) for v, b in zip(quay, LECH_CON_QUAY)))

    def la_ban(self):
        """HMC5883L: từ trường ở Hà Nội, Gauss."""
        sr, cr, sp, cp = math.sin(self.roll), math.cos(self.roll), math.sin(self.pitch), math.cos(self.pitch)
        n, d = 0.39, -0.25
        hf, hr = n * math.cos(self.yaw), -n * math.sin(self.yaw)
        f, u0 = hf * cp + d * sp, -hf * sp + d * cp
        r, u = hr * cr - u0 * sr, u0 * cr + hr * sr
        return f + self.nhieu(0.004), -r + self.nhieu(0.004), u + self.nhieu(0.004)

    def ap_suat(self):
        """BMP180, Pa."""
        return 101325 * (1 - self.z / 44330) ** 5.255 + self.nhieu(3)

    def gps(self):
        """NEO-6M: hai câu NMEA cho mỗi lần đo. Gọi 5 lần mỗi giây."""
        self.n_gps += 1
        self.cho_gps = 0 if self.mat_gps else self.cho_gps + 1
        giay = self.n_gps // 5
        gio = f"{9 + giay // 3600:02d}{giay // 60 % 60:02d}{giay % 60:02d}.{self.n_gps % 5 * 20:02d}"
        if self.cho_gps <= 10:                            # chưa bắt được vệ tinh
            return cau_nmea(f"GPGGA,{gio},,,,,0,00,99.9,,M,,M,,") + cau_nmea(f"GPRMC,{gio},V,,,,,,,301226,,,N")
        k = 0.2 / 30                                      # sai số khoảng 0,7 m, trôi chậm
        for i in (0, 1):
            self.lech_gps[i] += -self.lech_gps[i] * k + self.nhieu(0.5) * math.sqrt(2 * k)
        x = self.x + self.lech_gps[0] + self.nhieu(0.05)
        y = self.y + self.lech_gps[1] + self.nhieu(0.05)
        lat = do_phut(self.nha[0] + y / MET_MOI_DO, 2)
        lon = do_phut(self.nha[1] + x / (MET_MOI_DO * self.cos), 3)
        vx, vy = self.vx + self.nhieu(0.05), self.vy + self.nhieu(0.05)
        hai_ly, huong = math.hypot(vx, vy) * 1.94384, math.degrees(math.atan2(vx, vy)) % 360
        return (cau_nmea(f"GPGGA,{gio},{lat},N,{lon},E,1,09,0.9,{self.z + 8:.1f},M,-28.0,M,,")
                + cau_nmea(f"GPRMC,{gio},A,{lat},N,{lon},E,{hai_ly:.2f},{huong:.1f},301226,,,A"))
