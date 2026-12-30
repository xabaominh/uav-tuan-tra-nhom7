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


def nhan_duoc(ws, loai):
    return [t["data"] for t in ws.nhan if t["type"] == loai]


def su_kien(**them):
    d = dict(kind="CRASH", level="critical", lat=21, lon=105, message="UAV bị lật", **them)
    asyncio.run(main.handle_raw("uav/thu/event", json.dumps(d)))


def cac_canh_bao():
    return asyncio.run(main.alerts(50, None))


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

def test_other_pages_get_the_new_route():
    ws = WS(); main.live.sockets.add(ws)
    giao_lo_trinh()
    assert nhan_duoc(ws, "mission") == [LO_TRINH], "trang khác vẫn vẽ lộ trình cũ"

def test_other_pages_hear_that_an_alert_was_handled():
    ma = main.save_alert("CRASH", "critical", 0, 0, "thử")
    ws = WS(); main.live.sockets.add(ws)
    asyncio.run(main.ack_alert(ma, None))
    assert nhan_duoc(ws, "alert_acked") == [{"id": ma}]
    assert cac_canh_bao()[0]["acked"] is True

def test_alert_shown_at_once_while_database_busy():
    ws = WS(); main.live.sockets.add(ws)
    with db_bi_khoa():
        bat_dau = time.monotonic(); su_kien(); mat = time.monotonic() - bat_dau
        assert [c["kind"] for c in nhan_duoc(ws, "alert")] == ["CRASH"], "trang chưa thấy cảnh báo"
        assert mat < 0.9, f"cảnh báo hiện muộn {mat:.1f} giây"
        assert [c["kind"] for c in cac_canh_bao()] == ["CRASH"], "trang mở sau không thấy cảnh báo"
    asyncio.run(main.beat())
    assert [r["kind"] for r in main.rows("SELECT kind FROM alerts")] == ["CRASH"], "không ghi lại khi cơ sở dữ liệu rảnh"
    assert len(cac_canh_bao()) == 1

def test_alert_can_be_handled_while_database_busy():
    with db_bi_khoa():
        su_kien(); ma = cac_canh_bao()[0]["id"]
        asyncio.run(main.ack_alert(ma, None))
    asyncio.run(main.beat())
    assert [r["acked"] for r in main.rows("SELECT acked FROM alerts")] == [1]

def test_one_picture_per_person_while_database_busy():
    main.SNAP_DIR = Path(tam.name) / "anh-khi-ban"; main.SNAP_DIR.mkdir()
    telemetry(state="PATROL", alt=10)
    async def nam_lan():
        for _ in range(5):
            try:
                await main.on_camera_person(b"anh")
            except sqlite3.Error:
                pass
    with db_bi_khoa():
        asyncio.run(nam_lan())
    assert len(list(main.SNAP_DIR.iterdir())) == 1, "mỗi khung hình để lại một ảnh thừa"
    assert [(c["kind"], c["snapshot"]) for c in cac_canh_bao()] == [("INTRUDER", True)]

def test_uav_hears_which_alerts_arrived():
    su_kien(id=7); su_kien(id=8)
    assert main.client.da_gui[-1] == [7, 8], "UAV không biết cảnh báo nào đã tới nơi"
    main.client.da_gui.clear(); asyncio.run(main.beat())
    assert main.client.da_gui == [[7, 8]], "nhịp phải nhắc lại, vì tin trước có thể đã mất"

def test_alert_sent_again_is_not_doubled():
    ws = WS(); main.live.sockets.add(ws)
    su_kien(id=7); su_kien(id=7)
    assert len(cac_canh_bao()) == 1 and len(nhan_duoc(ws, "alert")) == 1
    su_kien(); su_kien()                             # UAV ảo không gửi id: hai lần là hai cảnh báo
    assert len(cac_canh_bao()) == 3

def test_command_is_stamped_with_the_uav_clock():
    ws = WS(); main.live.sockets.add(ws)
    dat_gio(1000); telemetry(ms=5000)
    dat_gio(1003); asyncio.run(main.command(main.Command(type="TAKEOFF"), {"token": "a", "username": "admin"}))
    assert main.client.da_gui[-1].get("at") == 8000, "UAV không có cách biết lệnh đã cũ"
    assert "ms" not in nhan_duoc(ws, "telemetry")[0]

def gui_http(duong, than):
    """Gửi một yêu cầu POST thẳng vào ứng dụng, không mở cổng mạng. Trả về mã HTTP."""
    token = asyncio.run(main.login(main.Login(username="admin", password="chi-de-thu")))["token"]
    tra_loi = []
    async def nhan():
        return {"type": "http.request", "body": than.encode()}
    async def tra(tin):
        tra_loi.append(tin)
    try:
        asyncio.run(main.app({
            "type": "http", "http_version": "1.1", "method": "POST", "scheme": "http", "path": duong,
            "query_string": b"", "headers": [(b"content-type", b"application/json"),
                                             (b"authorization", f"Bearer {token}".encode())]}, nhan, tra))
    except Exception:
        pass                             # mã 500 đã nằm trong câu trả lời
    return tra_loi[0]["status"]

def test_stick_must_be_a_real_number():
    telemetry(state="MANUAL", alt=10)
    for v in ("NaN", "1e999"):
        ma = gui_http("/api/uavs/thu/command", '{"type": "MANUAL", "params": {"forward": %s}}' % v)
        assert (ma, main.client.da_gui) == (422, []), (v, ma, main.client.da_gui)
    assert gui_http("/api/uavs/thu/command", '{"type": "MANUAL", "params": {"forward": 1}}') == 200

def test_env_file_saved_by_notepad():
    main.HERE = Path(tam.name)                       # Notepad có thể thêm dấu BOM ở đầu tệp
    (main.HERE / ".env").write_text("THU_DONG_DAU=1\nTHU_DONG_HAI=2\n", encoding="utf-8-sig")
    main.load_env()
    assert (os.environ.get("THU_DONG_DAU"), os.environ.get("THU_DONG_HAI")) == ("1", "2")

def test_new_password_ends_old_sessions():
    main.end_sessions_of_old_password()
    token = asyncio.run(main.login(main.Login(username="admin", password="chi-de-thu")))["token"]
    main.end_sessions_of_old_password(); assert main.find_session(token), "mở lại máy chủ mà mất phiên"
    main.ADMIN_PASS = "mat-khau-moi"
    try:
        main.end_sessions_of_old_password(); assert not main.find_session(token), "mật khẩu cũ vẫn vào được"
    finally:
        main.ADMIN_PASS = "chi-de-thu"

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
