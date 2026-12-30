"""Cho tests/test_firmware.py điều khiển logic bay Python qua stdin/stdout, giống tests/sim.cpp."""
import json
import sys

from logic_bay import ChuyenBay

for luong in (sys.stdin, sys.stdout):
    luong.reconfigure(encoding="utf-8")
bay, cho = ChuyenBay(), {}
for dong in sys.stdin:
    d = json.loads(dong)
    if "in" in d:
        cho.update(d["in"])
    elif "topic" in d:
        print("ack", json.dumps(bay.xu_ly(d["topic"], d["data"])))
    else:
        bay.cam_bien.update(cho)
        for _ in range(round(d["tick"] / 0.1)):
            bay.cap_nhat(0.1)
        for e in bay.su_kien:
            print("event", json.dumps(e))
        bay.su_kien.clear()
        print("telemetry", json.dumps(bay.telemetry()))
    print(".", flush=True)
