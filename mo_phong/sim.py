"""Cho tests/test_firmware.py điều khiển UAV Python qua stdin/stdout, giống tests/sim.cpp.
Dùng: python sim.py [hạt giống của nhiễu]"""
import json
import math
import sys

from logic_bay import Uav

for luong in (sys.stdin, sys.stdout):
    luong.reconfigure(encoding="utf-8")
uav, tuong, gan_nhat, du = Uav(), 0, 99, 0
bay, than, dinh_vi = uav.bay, uav.than, uav.dinh_vi
if len(sys.argv) > 1:
    than.ngau_nhien.seed(int(sys.argv[1]))


def nhin_tuong():
    """Tường rộng 3 m chắn ngang ở y = tuong. Trả về số đo của HC-SR04."""
    global gan_nhat
    xa, h = tuong - than.y, than.yaw
    if abs(than.x) < 1.5:
        gan_nhat = min(gan_nhat, abs(xa))
    thay = xa > 0 and abs(than.x + xa * math.tan(h)) < 1.5 and math.cos(h) > 0.7
    return min(xa / math.cos(h) * 100, 400) if thay else 400


for dong in sys.stdin:
    d = json.loads(dong)
    if "in" in d:
        i = d["in"]
        bay.cam_bien.update({k: i[k] for k in ("battery", "distance", "motion", "estop", "link") if k in i})
        than.nghieng = i.get("tilt", than.nghieng)
        than.gio = i.get("wind", than.gio)
        than.huong_gio = i.get("windDir", than.huong_gio)
        than.mat_gps = not i.get("gps", not than.mat_gps)
        tuong = i.get("wall", tuong)
    elif "topic" in d:
        print("ack", json.dumps(bay.xu_ly(d["topic"], d["data"])))
    else:
        lon_nhat = 0
        du += d["tick"]
        while du > 0.01:
            if tuong:
                bay.cam_bien["distance"] = nhin_tuong()
            uav.buoc()
            lon_nhat = max(lon_nhat, math.degrees(dinh_vi.nghieng()))
            du -= uav.DT
        for e in bay.su_kien:
            print("event", json.dumps(e))
        bay.su_kien.clear()
        print("telemetry", json.dumps(uav.telemetry()))
        that = {k: getattr(than, k) for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch")}
        print("truth", json.dumps({**that, "ex": dinh_vi.x, "ey": dinh_vi.y, "ez": dinh_vi.z,
                                   "most": lon_nhat, "nearest": gan_nhat}))
    print(".", flush=True)
