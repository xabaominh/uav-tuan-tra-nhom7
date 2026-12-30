"""Kiểm thử bay trong mô phỏng vật lý: thân UAV có quán tính, gió, nhiễu cảm biến; vị trí lấy từ GPS.
Chạy: python test_firmware.py <sim biên dịch từ sim.cpp, hoặc ../mo_phong/sim.py> [tên bài, nếu chỉ chạy vài bài]"""
import json
import math
import subprocess
import sys

HOME = (21.0639, 105.7879)


class Uav:
    def __init__(self):
        cmd = [sys.executable, sys.argv[1]] if sys.argv[1].endswith(".py") else [sys.argv[1]]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.events, self.t, self.true, self.tilt = [], {}, {}, 0
        self.run(4)                      # chờ GPS bắt vệ tinh

    def send(self, obj):
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()
        ack = None
        while (line := self.p.stdout.readline()).strip() != ".":
            assert line, "chương trình mô phỏng dừng đột ngột"
            kind, body = line.strip().split(" ", 1)
            if kind not in ("ack", "event", "telemetry", "truth"):
                continue                 # dòng in ra màn hình của chip
            body = json.loads(body)
            if kind == "ack":
                ack = body
            elif kind == "event":
                self.events.append(body["kind"])
            elif kind == "truth":        # vị trí thật, firmware không được biết
                self.true = body
                self.tilt = max(self.tilt, body["most"])
            else:
                self.t = body
        return ack

    def sense(self, **kw): self.send({"in": kw})
    def cmd(self, type, **params): return self.send({"topic": "command", "data": {"cmd_id": "1", "type": type, "params": params}})
    def mission(self, *pts, alt=10):
        return self.send({"topic": "mission", "data": {"cmd_id": "m", "alt": alt, "points": [{"lat": a, "lon": b} for a, b in pts]}})
    def run(self, s):
        self.send({"tick": s})
        return self.t["state"]
    def until(self, state, limit=300):
        for _ in range(limit):
            if self.run(1) == state:
                return
        raise AssertionError(f"không tới {state}, đang {self.t}")
    def off(self):
        """Vị trí firmware tính ra lệch vị trí thật bao nhiêu mét."""
        return math.hypot(self.true["ex"] - self.true["x"], self.true["ey"] - self.true["y"])


A, B = (21.0644, 105.7879), (21.0644, 105.7885)


def flying():
    u = Uav()
    assert u.mission(A, B)["ok"]
    assert u.cmd("TAKEOFF")["ok"]
    u.until("PATROL")
    return u


def test_full_patrol():
    u = flying()
    assert abs(u.t["alt"] - 10) < 1
    u.until("RTL"); u.until("IDLE")
    assert u.events == ["MISSION_DONE"] and u.t["alt"] == 0
    assert abs(u.t["lat"] - HOME[0]) < 3e-5 and abs(u.t["lon"] - HOME[1]) < 3e-5
    assert math.hypot(u.true["x"], u.true["y"]) < 3 and u.true["z"] == 0

def test_rejects():
    u = Uav()
    assert not u.cmd("LAND")["ok"]
    assert not u.mission()["ok"]
    assert not u.mission((22.0, 105.0))["ok"]
    assert not u.mission(*[A] * 17)["ok"]
    assert not u.cmd("NOPE")["ok"]
    u.sense(battery=25); u.run(0.1)
    assert u.cmd("TAKEOFF")["reason"]
    assert not flying().mission(A)["ok"]

def test_rejected_mission_keeps_old_route():
    u = Uav(); assert u.mission(A)["ok"]              # A ở phía bắc
    assert not u.mission((21.0634, 105.7879), (22.0, 105.0))["ok"]      # điểm đầu ở phía nam, điểm sau quá xa
    assert u.cmd("TAKEOFF")["ok"]; u.until("PATROL"); u.run(10)
    assert u.true["y"] > 5, u.true                    # vẫn bay theo lộ trình đã nhận

def test_no_mission_goes_manual():
    u = Uav(); u.cmd("TAKEOFF"); u.until("MANUAL")

def test_obstacle():
    u = flying(); u.sense(distance=30)
    assert u.run(0.5) == "AVOID"
    u.sense(distance=400); u.until("PATROL", 5); u.run(5)
    assert u.events == ["OBSTACLE"]

def test_obstacle_never_clears():
    u = flying(); u.sense(distance=30)
    assert u.run(9) == "AVOID"
    assert u.run(2) == "LAND" and u.events == ["OBSTACLE", "AVOID_TIMEOUT"]
    u.until("IDLE", 20)

def test_geofence():
    u = flying()
    for _ in range(1500):
        u.cmd("MANUAL", forward=1); u.run(0.5)
        if "GEOFENCE" in u.events: break
    assert u.t["state"] == "RTL" and u.events.count("GEOFENCE") == 1
    assert not u.cmd("MANUAL", forward=1)["ok"] and not u.cmd("START_PATROL")["ok"]
    u.run(45); assert u.cmd("MANUAL")["ok"]

def test_manual_while_low():
    u = flying(); u.cmd("LAND"); u.run(6.5)
    assert 0.5 < u.t["alt"] < 3
    u.cmd("MANUAL"); u.run(2); low = u.true["z"]      # giữ nguyên độ cao, không nhảy lên 3 m
    u.run(3); assert abs(u.true["z"] - low) < 0.7 and low < 2.7, (low, u.true)
    for _ in range(4): u.cmd("MANUAL", up=1); u.run(0.5)
    assert low + 1 < u.true["z"] < low + 5

def test_rtl_while_low_climbs_before_flying_home():
    u = flying(); u.run(8); u.cmd("LAND")             # đang ở giữa đường
    for _ in range(200):
        if u.true["z"] < 1.2: break
        u.run(0.1)
    x, y = u.true["x"], u.true["y"]
    assert math.hypot(x, y) > 10 and u.cmd("RTL")["ok"]
    while u.run(0.2) == "RTL":
        assert u.true["z"] > 0.4, u.true
        if math.hypot(u.true["x"] - x, u.true["y"] - y) > 2:
            assert u.true["z"] > 2.3, u.true          # độ cao bay tối thiểu là 3 m, trừ sai số đo
    assert math.hypot(u.true["x"], u.true["y"]) < 3 and u.t["state"] == "LAND"

def test_rtl_over_home_lands_without_climbing():
    u = Uav(); u.cmd("TAKEOFF")
    while u.true["z"] < 1: u.run(0.1)
    u.cmd("RTL"); high = 0
    while u.run(0.2) != "IDLE": high = max(high, u.true["z"])
    assert high < 2.3, high

def test_low_battery_during_avoid():
    u = flying(); u.run(6); u.sense(distance=30); u.run(0.5)
    u.sense(battery=15); u.run(0.1)
    assert "LOW_BATTERY" in u.events
    u.sense(distance=400); u.run(2)
    assert u.t["state"] == "RTL"
    assert not u.cmd("MANUAL", forward=1)["ok"]

def test_critical_battery():
    u = flying(); u.sense(battery=5)
    assert u.run(0.1) == "LAND"
    assert not u.cmd("RTL")["ok"]

def test_link_lost():
    u = flying(); u.sense(link=False)
    assert u.run(9) != "RTL"
    assert u.run(2) == "RTL"

def test_crash_and_reset():
    u = flying(); u.sense(tilt=80)
    assert u.run(0.6) == "EMERGENCY" and u.events == ["CRASH"]
    u.run(8)
    assert not u.cmd("RESET")["ok"]
    u.sense(tilt=0); u.run(2)
    assert u.cmd("RESET")["ok"] and u.run(0.1) == "IDLE"

def test_estop():
    u = flying(); assert u.cmd("ESTOP")["ok"]
    assert not u.cmd("RESET")["ok"]
    u.run(8); assert u.t["state"] == "EMERGENCY" and u.t["alt"] == 0 and u.true["z"] == 0
    assert u.cmd("RESET")["ok"]

def test_manual_deadman():
    u = flying(); assert u.cmd("MANUAL", forward=1)["ok"]
    for _ in range(8): u.cmd("MANUAL", forward=1); u.run(0.5)
    assert 2.4 < u.t["speed"] < 4.5
    u.run(5); assert u.t["speed"] < 0.6 and u.t["state"] == "MANUAL"
    assert u.cmd("START_PATROL")["ok"]; u.until("IDLE")

def test_manual_blocked_forward():
    u = flying(); u.cmd("MANUAL"); u.run(5); u.sense(distance=20); y = u.true["y"]
    for _ in range(6): u.cmd("MANUAL", forward=1); u.run(0.5)
    assert abs(u.true["y"] - y) < 1

def test_intruder_keeps_patrolling():
    u = flying(); u.sense(motion=True)
    assert u.run(3) == "PATROL" and u.events == ["INTRUDER"]

def test_late_command_is_refused():
    """`at` là giờ gửi, tính theo đồng hồ của UAV (`ms` trong telemetry)."""
    u = Uav(); u.run(12)
    def gui(type, tre): return u.send({"topic": "command", "data": {"cmd_id": "1", "type": type, "at": u.t["ms"] - tre}})
    assert "muộn" in gui("TAKEOFF", 11000).get("reason", ""), "lệnh cũ 11 giây vẫn làm UAV cất cánh"
    assert "muộn" in gui("TAKEOFF", -60000)["reason"]         # gửi từ trước khi UAV khởi động lại
    assert gui("TAKEOFF", 3000)["ok"]; u.run(5)
    assert gui("ESTOP", 11000)["ok"]                          # dừng khẩn cấp thì không bao giờ bỏ qua

def test_late_mission_is_refused():
    u = Uav(); u.run(12)
    d = {"cmd_id": "m", "alt": 10, "points": [{"lat": A[0], "lon": A[1]}], "at": u.t["ms"] - 11000}
    assert "muộn" in u.send({"topic": "mission", "data": d}).get("reason", "") and u.t["wpCount"] == 0

def test_manual_before_leaving_the_ground_stops_motors():
    u = Uav(); u.cmd("TAKEOFF"); u.cmd("MANUAL")
    u.until("IDLE", 15); assert u.true["z"] == 0

def test_manual_at_touchdown_stops_motors():
    u = flying(); u.cmd("LAND")
    while u.true["z"] > 0.02: u.run(0.1)
    if u.t["state"] == "LAND":
        u.cmd("MANUAL"); u.until("IDLE", 15)

def test_manual_pushing_forward_on_the_ground_stops_motors():
    u = Uav(); u.cmd("TAKEOFF")
    for _ in range(50):                                       # vẫn giữ phím tiến suốt 10 giây
        u.cmd("MANUAL", forward=1); u.run(0.2)
    assert u.t["state"] == "IDLE", u.t

def test_manual_from_the_ground_can_climb():
    u = Uav(); u.cmd("TAKEOFF"); u.cmd("MANUAL"); u.run(1)
    for _ in range(20): u.cmd("MANUAL", up=1); u.run(0.2)
    u.run(6); assert u.t["state"] == "MANUAL" and u.true["z"] > 2

def test_manual_refuses_nan():
    if not sys.argv[1].endswith(".py"): return                # ArduinoJson bỏ cả bản tin có NaN
    u = flying(); assert not u.cmd("MANUAL", forward=float("nan"))["ok"]

# ---------- Cảm biến và giữ thăng bằng ----------

def test_hover_in_wind():
    u = Uav(); u.cmd("TAKEOFF"); u.until("MANUAL"); u.sense(wind=8, windDir=90); u.run(10)
    x, y, z = u.true["x"], u.true["y"], u.true["z"]
    for _ in range(30):
        u.run(1)
        assert math.dist((x, y, z), (u.true["x"], u.true["y"], u.true["z"])) < 2.5 and u.true["most"] < 35
    assert abs(math.degrees(u.true["roll"])) > 5      # phải nghiêng về phía ngược gió mới đứng yên được

def test_patrol_in_wind():
    u = Uav(); u.sense(wind=8, windDir=200); u.mission(A, B); u.cmd("TAKEOFF"); u.until("RTL"); u.until("IDLE")
    assert u.events == ["MISSION_DONE"] and math.hypot(u.true["x"], u.true["y"]) < 3 and u.tilt < 40

def test_position_comes_from_gps():
    u = flying()
    for _ in range(20):
        u.run(1); assert u.off() < 2 and abs(u.true["ez"] - u.true["z"]) < 1
    assert 0 < u.off() and u.t["gps"] and u.t["sats"] >= 4

def test_no_takeoff_without_gps():
    u = Uav(); u.sense(gps=False); u.run(1)
    assert "GPS" in u.cmd("TAKEOFF")["reason"] and not u.t["gps"]
    u.sense(gps=True); u.run(4); assert u.cmd("TAKEOFF")["ok"]

def test_gps_lost_lands():
    u = flying(); u.run(4); u.sense(gps=False)
    assert u.run(1) == "PATROL"
    u.run(2); assert u.t["state"] == "LAND" and u.events == ["GPS_LOST"]
    assert "GPS" in u.cmd("RTL")["reason"] and "GPS" in u.cmd("MANUAL", forward=1)["reason"]
    u.until("IDLE", 30); assert u.true["z"] == 0 and u.tilt < 40

def test_recovers_from_push():
    u = Uav(); u.cmd("TAKEOFF"); u.until("MANUAL"); u.sense(tilt=40); u.run(0.4)
    assert u.true["roll"] > 0.4
    u.sense(tilt=0); u.run(5)
    assert u.t["state"] == "MANUAL" and abs(u.true["roll"]) < 0.15 and u.true["z"] > 8

def test_avoids_real_wall():
    """Né từ xa, không lao tới sát mới đổi hướng. Khoảng cách tính từ tâm UAV, cánh quạt vươn ra thêm."""
    for wind in (0, 5, 8):
        u = Uav(); u.sense(wind=wind, wall=30); u.mission(A); u.cmd("TAKEOFF"); u.until("PATROL")
        while u.run(0.1) == "PATROL": pass
        assert u.t["state"] == "AVOID" and 30 - u.true["y"] > 2.5, u.true
        u.until("RTL")
        assert u.events[0] == "OBSTACLE" and u.true["nearest"] > 1.3, (wind, u.true)

def test_manual_stops_before_real_wall():
    u = Uav(); u.sense(wall=30); u.cmd("TAKEOFF"); u.until("MANUAL")
    for _ in range(50): u.cmd("MANUAL", forward=1); u.run(0.4)
    assert u.t["state"] == "MANUAL" and 1.2 < u.true["nearest"] < 3, u.true


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 3 or n in sys.argv[2:])]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("ĐẠT  ", name)
        except AssertionError as e:
            bad += 1; print("HỎNG ", name, repr(e))
    print(f"{len(tests) - bad}/{len(tests)} đạt")
    sys.exit(bool(bad))
