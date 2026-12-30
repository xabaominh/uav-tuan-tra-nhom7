"""Kiểm thử máy chủ bằng cách gọi thẳng các hàm xử lý, không cần broker hay UAV.
Cần thư viện trong server/requirements.txt. Chạy: python tests/test_may_chu.py"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

tam = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(ADMIN_PASS="chi-de-thu", UAV_ID="thu", DB_PATH=str(Path(tam.name) / "uav.db"))
sys.path.insert(0, str(Path(__file__).parents[1] / "server"))
import main

LO_TRINH = {"id": 1, "name": "Cổng bắc", "points": [{"lat": 21.0644, "lon": 105.7879}]}


def telemetry(**them):
    d = dict(state="IDLE", lat=21.0639, lon=105.7879, alt=0, battery=100, distance=400, wp=0, **them)
    asyncio.run(main.handle_raw("uav/thu/telemetry", json.dumps(d)))


def giao_lo_trinh():
    main.live.assigning["m1"] = LO_TRINH
    asyncio.run(main.handle_raw("uav/thu/ack", '{"cmd_id": "m1", "ok": true}'))


def lo_trinh_dang_giao():
    return asyncio.run(main.uav_state(None))["mission"]


def lo_trinh_da_luu():
    return [json.loads(r["data"]) for r in main.rows("SELECT data FROM current_mission")]


def test_uav_restart_drops_route():
    giao_lo_trinh(); telemetry(wpCount=1)
    assert lo_trinh_dang_giao() == LO_TRINH and lo_trinh_da_luu() == [LO_TRINH]
    telemetry(wpCount=0)                 # UAV vừa khởi động lại, không còn lộ trình
    assert lo_trinh_dang_giao() is None, "vẫn hiện lộ trình cũ"
    assert lo_trinh_da_luu() == [], "máy chủ chạy lại sẽ hiện lộ trình cũ"

def test_new_route_after_uav_restart():
    telemetry(wpCount=0); giao_lo_trinh(); telemetry(wpCount=1)
    assert lo_trinh_dang_giao() == LO_TRINH and lo_trinh_da_luu() == [LO_TRINH]

def test_telemetry_without_count_keeps_route():
    giao_lo_trinh(); telemetry()         # bản tin không có wpCount thì chưa đủ căn cứ để bỏ
    assert lo_trinh_dang_giao() == LO_TRINH and lo_trinh_da_luu() == [LO_TRINH]


if __name__ == "__main__":
    hong = 0
    bai = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for ten, ham in bai:
        main.live.state, main.live.mission = {}, None
        main.db.execute("DELETE FROM current_mission")
        try:
            ham(); print("ĐẠT  ", ten)
        except AssertionError as e:
            hong += 1; print("HỎNG ", ten, repr(e))
    main.db.close()
    print(f"{len(bai) - hong}/{len(bai)} đạt")
    sys.exit(bool(hong))
