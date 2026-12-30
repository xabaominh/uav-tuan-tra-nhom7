"""Kiểm thử logic bay. Chạy: python test_firmware.py <sim biên dịch từ sim.cpp, hoặc ../mo_phong/sim.py>"""
import json
import subprocess
import sys

HOME = (21.0639, 105.7879)


class Uav:
    def __init__(self):
        cmd = [sys.executable, sys.argv[1]] if sys.argv[1].endswith(".py") else [sys.argv[1]]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.events, self.t = [], {}

    def send(self, obj):
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()
        ack = None
        while (line := self.p.stdout.readline().strip()) != ".":
            kind, body = line.split(" ", 1)
            body = json.loads(body)
            if kind == "ack":
                ack = body
            elif kind == "event":
                self.events.append(body["kind"])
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


A, B = (21.0644, 105.7879), (21.0644, 105.7885)


def flying():
    u = Uav()
    assert u.mission(A, B)["ok"]
    assert u.cmd("TAKEOFF")["ok"]
    u.until("PATROL")
    return u


def test_full_patrol():
    u = flying()
    assert u.t["alt"] == 10
    u.until("RTL"); u.until("IDLE")
    assert "MISSION_DONE" in u.events and u.t["alt"] == 0
    assert abs(u.t["lat"] - HOME[0]) < 3e-5 and abs(u.t["lon"] - HOME[1]) < 3e-5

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

def test_no_mission_goes_manual():
    u = Uav(); u.cmd("TAKEOFF"); u.until("MANUAL")

def test_obstacle():
    u = flying(); u.sense(distance=30)
    assert u.run(0.5) == "AVOID"
    u.sense(distance=400); u.until("PATROL", 5)
    assert u.events == ["OBSTACLE"]

def test_obstacle_never_clears():
    u = flying(); u.sense(distance=30)
    assert u.run(9) == "AVOID"
    assert u.run(2) == "LAND" and u.events == ["OBSTACLE", "AVOID_TIMEOUT"]
    u.until("IDLE", 10)

def test_geofence():
    u = flying()
    for _ in range(1100):
        u.cmd("MANUAL", forward=1); u.run(0.5)
        if "GEOFENCE" in u.events: break
    assert u.t["state"] == "RTL" and u.events.count("GEOFENCE") == 1
    assert not u.cmd("MANUAL", forward=1)["ok"] and not u.cmd("START_PATROL")["ok"]
    u.run(30); assert u.cmd("MANUAL")["ok"]

def test_manual_while_low():
    u = flying(); u.cmd("LAND"); u.run(4.5)
    low = u.t["alt"]; assert low < 3
    u.cmd("MANUAL"); u.run(0.5); assert u.t["alt"] == low
    u.cmd("MANUAL", up=1); u.run(0.5); assert low < u.t["alt"] <= low + 1.1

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
    assert u.run(0.1) == "EMERGENCY" and u.events == ["CRASH"]
    u.run(5)
    assert not u.cmd("RESET")["ok"]
    u.sense(tilt=0); u.run(0.1)
    assert u.cmd("RESET")["ok"] and u.run(0.1) == "IDLE"

def test_estop():
    u = flying(); assert u.cmd("ESTOP")["ok"]
    u.run(3); assert u.t["state"] == "EMERGENCY" and u.t["alt"] == 0

def test_manual_deadman():
    u = flying(); assert u.cmd("MANUAL", forward=1)["ok"]
    u.run(0.5); assert u.t["speed"] == 4
    u.run(2); assert u.t["speed"] == 0 and u.t["state"] == "MANUAL"
    assert u.cmd("START_PATROL")["ok"]; u.until("IDLE")

def test_manual_blocked_forward():
    u = flying(); u.sense(distance=20); u.cmd("MANUAL", forward=1); u.run(0.5)
    assert u.t["speed"] == 0

def test_intruder_keeps_patrolling():
    u = flying(); u.sense(motion=True)
    assert u.run(3) == "PATROL" and u.events == ["INTRUDER"]


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("ĐẠT  ", name)
        except AssertionError as e:
            bad += 1; print("HỎNG ", name, e)
    print(f"{len(tests) - bad}/{len(tests)} đạt")
    sys.exit(bool(bad))
