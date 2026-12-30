"""Kiểm thử máy chủ bằng cách gọi thẳng các hàm xử lý, không cần broker hay UAV.
Cần thư viện trong server/requirements.txt. Chạy: python tests/test_may_chu.py"""
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

tam = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(ADMIN_PASS="chi-de-thu", UAV_ID="thu", DB_PATH=str(Path(tam.name) / "uav.db"))
sys.path.insert(0, str(Path(__file__).parents[1] / "server"))
import camera
import main

LO_TRINH = {"id": 1, "name": "Cổng bắc", "points": [{"lat": 21.0644, "lon": 105.7879}]}


class WS:
    """WebSocket giả. treo: phía kia không trả lời nữa, nên gửi hay đóng đều phải chờ mãi."""
    def __init__(self, treo=False, anh=()):
        self.treo, self.anh = treo, list(anh)
        self.nhan, self.da_dong, self.da_mo = [], None, False

    async def accept(self):
        self.da_mo = True

    async def send_text(self, text):
        if self.treo:
            await asyncio.sleep(60)
        self.nhan.append(json.loads(text))

    async def close(self, code=1000):
        self.da_dong = code
        if self.treo:
            await asyncio.sleep(60)

    async def receive_bytes(self):
        if not self.anh:
            raise main.WebSocketDisconnect()
        await asyncio.sleep(0.15)
        return self.anh.pop(0)


def telemetry(**them):
    d = {**dict(state="IDLE", lat=21.0639, lon=105.7879, alt=0, battery=100, distance=400, wp=0), **them}
    asyncio.run(main.handle_raw("uav/thu/telemetry", json.dumps(d)))


def lam_moi():
    """Đưa máy chủ về như lúc mới mở, MQTT chỉ ghi lại những gì đã gửi."""
    for bang in ("current_mission", "telemetry", "flights", "alerts", "commands"):
        main.db.execute(f"DELETE FROM {bang}")
    main.live = main.Live()
    main.live.assigning, main.live.sockets = {}, set()
    main.time = time
    main.SNAP_DIR = Path(tam.name) / "anh-canh-bao"
    da_gui = []
    main.client = SimpleNamespace(is_connected=lambda: True, da_gui=da_gui,
                                  publish=lambda chu_de, tin, qos=0: da_gui.append(json.loads(tin)))


def dat_gio(giay):
    main.time = SimpleNamespace(time=lambda: giay)


@contextmanager
def db_bi_khoa():
    """Một chương trình khác đang ghi dở vào cùng tệp cơ sở dữ liệu."""
    khac = sqlite3.connect(main.DB_PATH, isolation_level=None)
    khac.execute("BEGIN IMMEDIATE")
    try:
        yield
    finally:
        khac.execute("ROLLBACK"); khac.close()


def chuyen_bay():
    return asyncio.run(main.flights(None))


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

def test_estop_sent_while_database_busy():
    telemetry(state="PATROL")
    with db_bi_khoa():
        bat_dau = time.monotonic()
        asyncio.run(main.command(main.Command(type="ESTOP"), {"token": "a", "username": "admin"}))
        mat = time.monotonic() - bat_dau
    assert [t["type"] for t in main.client.da_gui] == ["ESTOP"]
    assert mat < 1, f"lệnh dừng bị giữ lại {mat:.1f} giây"

def test_live_data_flows_while_database_busy():
    ws = WS(); main.live.sockets.add(ws)
    with db_bi_khoa():
        bat_dau = time.monotonic()
        telemetry(state="PATROL", alt=12)
        asyncio.run(main.handle_raw("uav/thu/ack", '{"cmd_id": "c1", "ok": true}'))
        mat = time.monotonic() - bat_dau
    assert [t["type"] for t in ws.nhan if t["type"] != "status"] == ["telemetry", "ack"], ws.nhan
    assert mat < 2, f"máy chủ đứng {mat:.1f} giây"

def test_alert_waits_until_database_is_free():
    ws = WS(); main.live.sockets.add(ws)
    tin = dict(kind="CRASH", level="critical", lat=21, lon=105, message="UAV bị lật")
    async def chay():
        with db_bi_khoa():
            viec = asyncio.create_task(main.handle_raw("uav/thu/event", json.dumps(tin)))
            await asyncio.sleep(0.8)
        await asyncio.wait_for(viec, 3)
    asyncio.run(chay())
    assert [c["kind"] for c in asyncio.run(main.alerts(50, None))] == ["CRASH"], "mất cảnh báo khi cơ sở dữ liệu bận"
    assert [t["data"]["kind"] for t in ws.nhan if t["type"] == "alert"] == ["CRASH"]

def test_estop_on_ground_is_not_a_flight():
    telemetry(); telemetry(state="EMERGENCY"); telemetry(state="EMERGENCY"); telemetry()
    assert chuyen_bay() == []

def test_emergency_in_the_air_stays_in_the_flight():
    telemetry(state="PATROL", alt=10); telemetry(state="EMERGENCY", alt=5); telemetry()
    assert [c["samples"] for c in chuyen_bay()] == [2]

def test_flight_ends_at_last_sample_when_uav_disappears():
    dat_gio(1000); telemetry(state="PATROL", alt=10)
    dat_gio(1020); telemetry(state="PATROL", alt=10)
    dat_gio(4600); telemetry()                       # một tiếng sau UAV mới có lại, đang ở mặt đất
    assert [(c["started"], c["ended"]) for c in chuyen_bay()] == [(1000, 1020)]

def test_uav_back_after_long_silence_starts_new_flight():
    dat_gio(1000); telemetry(state="PATROL", alt=10)
    dat_gio(1060); telemetry(state="PATROL", alt=10)  # mất sóng ngắn thì vẫn là chuyến cũ
    dat_gio(4600); telemetry(state="PATROL", alt=10)
    assert [(c["started"], c["ended"]) for c in chuyen_bay()] == [(4600, None), (1000, 1060)]

def test_flight_of_missing_uav_does_not_stay_open():
    dat_gio(1000); telemetry(state="PATROL", alt=10)
    dat_gio(1060); asyncio.run(main.beat()); assert chuyen_bay()[0]["ended"] is None
    dat_gio(1200); asyncio.run(main.beat()); assert chuyen_bay()[0]["ended"] == 1000   # UAV không bao giờ có sóng lại

def test_slow_page_is_closed_so_it_reconnects():
    async def chay():
        cham, nhanh = WS(treo=True), WS()
        main.live.sockets |= {cham, nhanh}
        await main.broadcast("telemetry", {})
        await asyncio.sleep(0.05)
        return cham, nhanh
    cham, nhanh = asyncio.run(chay())
    assert cham.da_dong is not None, "trang chậm bị bỏ rơi mà không hay biết"
    assert nhanh.nhan and nhanh.da_dong is None

def test_negative_limit_does_not_return_everything():
    for _ in range(3):
        main.save_alert("CRASH", "critical", 0, 0, "thử")
    telemetry(); asyncio.run(main.command(main.Command(type="LAND"), {"token": "a", "username": "admin"}))
    assert asyncio.run(main.alerts(-1, None)) == [] and asyncio.run(main.commands(-1, None)) == []
    assert len(asyncio.run(main.alerts(2, None))) == 2

def test_person_alert_saved_when_picture_cannot_be():
    telemetry(state="PATROL", alt=10)
    main.SNAP_DIR = Path(tam.name) / "khong-co"      # thư mục ảnh bị xóa hoặc ổ đĩa đầy
    asyncio.run(main.on_camera_person(b"anh"))
    assert [(c["kind"], c["snapshot"]) for c in asyncio.run(main.alerts(50, None))] == [("INTRUDER", False)]

def chay_camera(nguon, khi_thay_nguoi, cu=None):
    """Cho nguồn phát hết ảnh qua mô hình luôn thấy một người."""
    async def phat(_loai, _du_lieu):
        pass

    async def chay():
        c = camera.Camera()
        c.phat, c.khi_thay_nguoi, c.nguon = phat, khi_thay_nguoi, cu
        await asyncio.wait_for(c.nhan(nguon, "webcam", giu_cho=False), 3)
        await asyncio.sleep(0.05)
    camera.may_nhan_dien = SimpleNamespace(tim_nguoi=lambda _anh: [[0, 0, 1, 1, 0.9]])
    camera.ve_khung = lambda anh, _khung: anh
    asyncio.run(chay())

def test_detection_survives_a_failed_alert():
    lan = []
    async def bao(_anh):
        lan.append(1)
        if len(lan) == 1:
            raise OSError("ổ đĩa đầy")
    chay_camera(WS(anh=[b"\xff\xd8"] * 6), bao)
    assert len(lan) > 1, "một lần báo lỗi là ngừng nhận diện hẳn"

def test_new_camera_does_not_wait_for_hung_one():
    async def bao(_anh):
        pass
    cu, moi = WS(treo=True), WS()
    try:
        chay_camera(moi, bao, cu)
    except asyncio.TimeoutError:
        pass
    assert moi.da_mo, "nguồn mới phải chờ nguồn cũ đang treo"
    assert cu.da_dong == 4409

def test_camera_is_free_after_source_leaves_while_connecting():
    class RoiDi(WS):
        async def accept(self):
            raise main.WebSocketDisconnect()

    async def chay():
        c = camera.Camera()
        async def phat(_loai, _du_lieu):
            pass
        c.phat = phat
        try:
            await c.nhan(RoiDi(), "webcam", giu_cho=True)
        except main.WebSocketDisconnect:
            pass
        return c.trang_thai()["on"]
    assert asyncio.run(chay()) is False, "nguồn đã đi mà camera vẫn báo bận"


if __name__ == "__main__":
    hong = 0
    bai = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for ten, ham in bai:
        lam_moi()
        try:
            ham(); print("ĐẠT  ", ten)
        except Exception as e:
            hong += 1; print("HỎNG ", ten, repr(e))
    main.db.close()
    print(f"{len(bai) - hong}/{len(bai)} đạt")
    sys.exit(bool(hong))
