"""Kiểm thử hợp đồng của máy chủ từ bên ngoài, qua HTTP, WebSocket và MQTT, nên chạy được với cả hai bản.

python tests/test_hop_dong.py python            mọi nhóm, với server/
python tests/test_hop_dong.py java lenh camera  chỉ hai nhóm, với server-java/target/uav-server.jar
Cần thư viện trong server/requirements*.txt và mo_phong/requirements.txt. Không đụng tới broker công cộng."""
import functools
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paho.mqtt.client as mqtt
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
import chay

SERVER = Path(os.getenv("THU_MUC_SERVER", GOC / "server"))      # đổi sang bản chép để thử cố tình làm hỏng
JAR = GOC / "server-java" / "target" / "uav-server.jar"
ANH = GOC / "tests" / "anh"
JPEG = b"\xff\xd8"
KHONG_TOKEN = ""


class BoQua(Exception):
    """Bài không áp dụng được trên máy này."""


def cong_trong():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def dang_mo(cong):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", cong)) == 0


@functools.cache
def tim_java():
    return chay.tim_jdk() / "bin" / "java"


def tat_han(tien_trinh, cong):
    """Tắt đột ngột rồi chờ cổng đóng hẳn: Windows còn nhận kết nối thêm một lúc rất ngắn sau khi tiến trình chết."""
    tien_trinh.kill()
    tien_trinh.wait()
    cho(lambda: not dang_mo(cong))


def cho(viec, giay=5, nhip=0.05):
    """Chờ tới khi viec() trả về giá trị đúng rồi trả lại giá trị đó. Hết giờ thì trả về lần thử cuối."""
    het = time.monotonic() + giay
    while True:
        kq = viec()
        if kq or time.monotonic() > het:
            return kq
        time.sleep(nhip)


def la(co, phai):
    assert co == phai, f"được {co!r}, phải là {phai!r}"


# ---------- Ba phía quanh máy chủ ----------

class Broker:
    def __init__(self):
        self.cong = cong_trong()
        self.mo()

    def mo(self):
        self.tien_trinh = subprocess.Popen([sys.executable, "broker.py", str(self.cong)], cwd=GOC / "mo_phong",
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        assert cho(lambda: dang_mo(self.cong), 20), "broker không mở được"

    def tat(self):
        tat_han(self.tien_trinh, self.cong)


class MayChu:
    def __init__(self, loai, thu_muc, cong_mqtt, server=SERVER, jar=JAR, **bien):
        self.loai, self.thu_muc, self.server, self.jar = loai, Path(thu_muc), Path(server), Path(jar)
        self.cong, self.tien_trinh = cong_trong(), None
        self.bien = {"ADMIN_USER": "admin", "ADMIN_PASS": "chi-de-thu", "UAV_ID": "thu", "UAV_NAME": "UAV thử",
                     "UAV_SIM": "1", "OFFLINE_AFTER": "3", "DB_PATH": str(self.thu_muc / "uav.db"),
                     "MQTT_HOST": "127.0.0.1", "MQTT_PORT": str(cong_mqtt), "MQTT_TLS": "0",
                     "MQTT_USER": "", "MQTT_PASS": "", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
                     "UAV_HOME": str(self.server), **bien}

    def lenh(self):
        if self.loai == "python":
            return [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(self.cong),
                    "--log-level", "warning"]
        return [str(tim_java()), "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8", "-jar", os.path.relpath(self.jar, self.server),
                f"--server.port={self.cong}"]

    def chay(self, **bien):
        self.bien.update(bien)
        self.nhat_ky = open(self.thu_muc / "may-chu.log", "ab")
        self.tien_trinh = subprocess.Popen(self.lenh(), cwd=self.server, env={**os.environ, **self.bien},
                                           stdout=self.nhat_ky, stderr=subprocess.STDOUT)

    def mo(self, **bien):
        self.chay(**bien)
        bat_dau = time.monotonic()
        mo = cho(lambda: dang_mo(self.cong) or self.tien_trinh.poll() is not None, 40)
        assert mo and self.tien_trinh.poll() is None, (
            f"máy chủ không mở được sau {time.monotonic() - bat_dau:.1f} giây, mã thoát {self.tien_trinh.poll()}:\n"
            + self.doc_nhat_ky())

    def tat(self):
        """Tắt đột ngột, vì dữ liệu phải còn cả khi máy chủ không kịp dọn dẹp."""
        if self.tien_trinh:
            tat_han(self.tien_trinh, self.cong)
            self.nhat_ky.close()

    def doc_nhat_ky(self):
        return (self.thu_muc / "may-chu.log").read_text(encoding="utf-8", errors="replace")[-1500:]

    def http(self, method, duong, than=None, headers=()):
        c = http.client.HTTPConnection("127.0.0.1", self.cong, timeout=10)
        try:
            c.request(method, duong, than, dict(headers))
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()

    def goi(self, method, duong, than=None, token=KHONG_TOKEN):
        """than là chuỗi thì gửi nguyên văn. Trả về (mã, JSON)."""
        if than is not None and not isinstance(than, str):
            than = json.dumps(than)
        ma, _, nhan = self.http(method, "/api" + duong, than and than.encode(),
                                {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
        return ma, json.loads(nhan) if nhan else None

    def dang_nhap(self):
        ma, d = self.goi("POST", "/login", {"username": "admin", "password": self.bien["ADMIN_PASS"]})
        la(ma, 200)
        return d["token"]

    def ws(self, duong):
        return connect(f"ws://127.0.0.1:{self.cong}{duong}", open_timeout=10, proxy=None, max_size=None)


class Nghe:
    """Một trang đang mở: gom mọi tin nhận được từ một WebSocket."""
    def __init__(self, ws):
        self.ws, self.tin, self.ma_dong = ws, [], None
        threading.Thread(target=self._doc, daemon=True).start()

    def _doc(self):
        try:
            for t in self.ws:
                self.tin.append((time.monotonic(), t if isinstance(t, bytes) else json.loads(t)))
        except ConnectionClosed:
            pass
        self.ma_dong = self.ws.close_code

    def loai(self, ten):
        return [t["data"] for _, t in self.tin if t["type"] == ten]

    def anh(self):
        return [t for _, t in self.tin]

    def cho(self, ten, dung=lambda d: True, giay=5):
        kq = cho(lambda: [d for d in self.loai(ten) if dung(d)], giay)
        assert kq, f"không có tin {ten} như mong đợi, đã nhận {self.loai(ten)[-3:]}"
        return kq[0]

    def dong(self):
        self.ws.close()


class UavGia:
    """UAV ở phía bên kia broker. Có nhip thì tự gửi lại telemetry gần nhất theo nhịp đó."""
    def __init__(self, cong, nhip=None):
        self.goc, self.nhan, self.nhip, self.dang_gui = "uav/thu/", [], nhip, True
        self.bat_dau, self.tra_loi = time.monotonic(), None
        self.cuoi = dict(state="IDLE", lat=21.0639, lon=105.7879, alt=0, battery=100, distance=400, wp=0)
        c = self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        c.will_set(self.goc + "status", '{"online":false}', 1, True)
        c.reconnect_delay_set(1, 2)
        c.on_connect, c.on_message = self._khi_noi, self._khi_nhan
        c.connect("127.0.0.1", cong, 30)
        c.loop_start()
        threading.Thread(target=self._deu_dan, daemon=True).start()

    def _khi_noi(self, c, *_):
        c.subscribe([(self.goc + t, 1) for t in ("command", "mission", "sim", "heartbeat")])
        c.publish(self.goc + "status", '{"online":true}', 1, True)

    def _khi_nhan(self, _c, _u, m):
        duoi, d = m.topic.rsplit("/", 1)[-1], json.loads(m.payload)
        self.nhan.append((duoi, d, self.dong_ho()))
        if self.tra_loi and duoi in ("command", "mission"):
            self.tra_loi(d)

    def _deu_dan(self):
        while True:
            time.sleep(self.nhip or 0.2)
            if self.nhip and self.dang_gui:
                self.bay()

    def dong_ho(self):
        """Mili giây từ lúc UAV mở máy."""
        return 5000 + int((time.monotonic() - self.bat_dau) * 1000)

    def gui(self, duoi, tin):
        self.c.publish(self.goc + duoi, tin if isinstance(tin, str) else json.dumps(tin), 1)

    def bay(self, **them):
        self.cuoi = {**self.cuoi, **them}
        self.gui("telemetry", {**self.cuoi, "ms": self.dong_ho()})

    def im(self):
        self.dang_gui = False

    def noi(self):
        self.dang_gui = True

    def cua(self, duoi):
        return [d for t, d, _ in list(self.nhan) if t == duoi]

    def cho(self, duoi, dung=lambda d: True, giay=3):
        kq = cho(lambda: [d for d in self.cua(duoi) if dung(d)], giay)
        assert kq, f"UAV không nhận được {duoi} như mong đợi, đã nhận {self.cua(duoi)[-3:]}"
        return kq[0]

    def tat(self):
        self.im()
        self.c.loop_stop()
        self.c.disconnect()


class Bo:
    """Một nhóm bài dùng chung: broker, máy chủ, thư mục dữ liệu riêng, và UAV giả khi cần."""
    def __init__(self, loai, **bien):
        self.tam = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.broker, self._uav, self._token, self.trang = Broker(), None, None, []
        self.may = MayChu(loai, self.tam.name, self.broker.cong, **bien)
        try:
            self.may.mo()
        except AssertionError:
            self.dong()
            raise

    @property
    def token(self):
        self._token = self._token or self.may.dang_nhap()
        return self._token

    def goi(self, method, duong, than=None):
        return self.may.goi(method, duong, than, self.token)

    def lay(self, duong):
        ma, d = self.goi("GET", duong)
        la(ma, 200)
        return d

    def uav(self, nhip=0.3):
        if not self._uav:
            self._uav = UavGia(self.broker.cong, nhip)
        self._uav.nhip = nhip
        self._uav.noi()
        self.cho_noi()
        return self._uav

    def cho_noi(self, giay=15):
        def thu():
            self._uav.bay()
            return self.lay("/uavs")[0]["online"]
        assert cho(thu, giay, 0.3), "máy chủ không nghe được UAV"

    def nghe(self, duong="/ws", **them):
        q = "".join(f"&{k}={v}" for k, v in them.items())
        t = Nghe(self.may.ws(f"{duong}?token={self.token}{q}"))
        self.trang.append(t)
        return t

    def nguon(self, **them):
        q = "".join(f"&{k}={v}" for k, v in them.items())
        return self.may.ws(f"/ws/camera/in?token={self.token}{q}")

    def dong(self):
        if self._uav:
            self._uav.tat()
        self.may.tat()
        self.broker.tat()
        self.tam.cleanup()


BAI = {}


def nhom(ten):
    def them(ham):
        BAI.setdefault(ten, []).append(ham)
        return ham
    return them


# ---------- Phiên đăng nhập ----------

@nhom("phien")
def test_wrong_password_is_refused_slowly(bo):
    bat_dau = time.monotonic()
    ma, d = bo.may.goi("POST", "/login", {"username": "admin", "password": "sai"})
    la((ma, d), (401, {"detail": "Sai tên đăng nhập hoặc mật khẩu"}))
    assert time.monotonic() - bat_dau >= 1, "không làm chậm việc dò mật khẩu"

@nhom("phien")
def test_login_gives_a_long_token(bo):
    ma, d = bo.may.goi("POST", "/login", {"username": "admin", "password": "chi-de-thu"})
    la((ma, set(d), d["username"], len(d["token"])), (200, {"token", "username"}, "admin", 43))

@nhom("phien")
def test_everything_needs_a_token(bo):
    for duong in ("/uavs", "/missions", "/alerts", "/flights", "/commands"):
        for token in (KHONG_TOKEN, "sai"):
            la((duong, *bo.may.goi("GET", duong, token=token)), (duong, 401, {"detail": "Cần đăng nhập"}))

@nhom("phien")
def test_logout_ends_the_token(bo):
    token = bo.may.dang_nhap()
    la(bo.may.goi("POST", "/logout", token=token), (200, {"ok": True}))
    la(bo.may.goi("GET", "/uavs", token=token)[0], 401)

@nhom("phien")
def test_bad_login_body(bo):
    for than in ({"username": "admin"}, "không phải JSON", '{"username": "admin", "password": null}'):
        la((than, bo.may.goi("POST", "/login", than)[0]), (than, 422))

@nhom("phien")
def test_new_password_ends_old_sessions(bo):
    token = bo.may.dang_nhap()
    bo.may.tat(); bo.may.mo()
    assert bo.may.goi("GET", "/uavs", token=token)[0] != 401, "mở lại máy chủ mà mất phiên"
    bo.may.tat(); bo.may.mo(ADMIN_PASS="mat-khau-moi")
    la(bo.may.goi("GET", "/uavs", token=token)[0], 401)

@nhom("phien")
def test_no_password_no_server(bo):
    bo.may.tat()
    bo.may.chay(ADMIN_PASS="")
    ma = cho(lambda: bo.may.tien_trinh.poll(), 20)
    assert ma, f"máy chủ vẫn chạy khi chưa đặt mật khẩu ({ma})"
    assert "Thiếu ADMIN_PASS hoặc UAV_ID" in bo.may.doc_nhat_ky()


# ---------- Lộ trình ----------

DIEM = {"lat": 21.0644, "lon": 105.7879}

@nhom("lo_trinh")
def test_mission_is_kept_as_sent(bo):
    ma, d = bo.goi("POST", "/missions", {"name": "Cổng bắc", "points": [DIEM]})
    la((ma, set(d)), (200, {"id"}))
    m = bo.lay("/missions")[0]
    la((m["id"], m["name"], m["alt"], m["points"]), (d["id"], "Cổng bắc", 10, [DIEM]))
    assert abs(m["created"] - time.time()) < 5

@nhom("lo_trinh")
def test_bad_missions_are_refused(bo):
    dung = {"name": "a", "alt": 10, "points": [DIEM]}
    for sai in (dict(points=[]), dict(points=[DIEM] * 17), dict(alt=2.9), dict(alt=50.1), dict(name=""),
                dict(name="a" * 81), dict(points=[{"lat": 90.1, "lon": 0}]), dict(points=[{"lat": 0, "lon": "abc"}]),
                dict(points=[{"lat": 0}]), dict(points=None), dict(name=None)):
        la((sai, bo.goi("POST", "/missions", {**dung, **sai})[0]), (sai, 422))
    for duoc in (dict(points=[DIEM] * 16), dict(alt=3), dict(alt=50), dict(name="a" * 80)):
        la((duoc, bo.goi("POST", "/missions", {**dung, **duoc})[0]), (duoc, 200))

@nhom("lo_trinh")
def test_mission_can_be_deleted_twice(bo):
    ma = bo.goi("POST", "/missions", {"name": "xóa", "points": [DIEM]})[1]["id"]
    for _ in range(2):
        la(bo.goi("DELETE", f"/missions/{ma}"), (200, {"ok": True}))
    assert ma not in [m["id"] for m in bo.lay("/missions")]


# ---------- Website ----------

@nhom("web")
def test_website_is_served(bo):
    ma, h, than = bo.may.http("GET", "/")
    la((ma, h.get_content_type()), (200, "text/html"))
    js = than.decode().split('src="', 1)[1].split('"', 1)[0]
    ma, h, _ = bo.may.http("GET", js)
    assert ma == 200 and "javascript" in h.get_content_type(), (js, ma, h.get_content_type())
    la(bo.may.http("GET", "/khong-co.js")[0], 404)

@nhom("web")
def test_other_sites_may_call_the_api(bo):
    ma, h, _ = bo.may.http("OPTIONS", "/api/uavs", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})
    la((ma, h["Access-Control-Allow-Origin"]), (200, "*"))
    assert "authorization" in h["Access-Control-Allow-Headers"].lower()
    _, h, _ = bo.may.http("GET", "/api/uavs", headers={"Origin": "http://localhost:5173"})
    la(h["Access-Control-Allow-Origin"], "*")       # cả khi bị từ chối, để trang đọc được lý do


# ---------- Trạng thái UAV ----------

@nhom("uav")
def test_uav_before_it_connects(bo):
    la(bo.lay("/uavs"), [{"id": "thu", "name": "UAV thử", "online": False, "sim": True}])
    la(bo.lay("/uavs/thu/state"), {"online": False, "mission": None})
    la(bo.goi("GET", "/uavs/khac/state"), (404, {"detail": "Không có UAV này"}))

@nhom("uav")
def test_state_keeps_every_field(bo):
    uav = bo.uav()
    uav.bay(roll=1.5, people=[{"lat": 21.0, "lon": 105.0}])
    s = cho(lambda: (lambda s: "roll" in s and s)(bo.lay("/uavs/thu/state")))
    la((s["roll"], s["people"], s["online"], s["mission"]), (1.5, [{"lat": 21.0, "lon": 105.0}], True, None))
    la((s["state"], s["lat"], s["battery"]), ("IDLE", 21.0639, 100))
    assert "ms" not in s and abs(s["ts"] - time.time()) < 2

@nhom("uav")
def test_silent_uav_is_offline(bo):
    uav, trang = bo.uav(), bo.nghe()
    uav.im()
    trang.cho("status", lambda d: not d["online"], 9)
    la(bo.lay("/uavs")[0]["online"], False)
    uav.noi()
    assert cho(lambda: trang.loai("status")[-1]["online"], 5)

@nhom("uav")
def test_bad_messages_do_no_harm(bo):
    uav = bo.uav()
    for duoi in ("telemetry", "event", "status", "ack"):
        for tin in ("x", "5", "[]", "{}"):
            uav.gui(duoi, tin)
    uav.bay(alt=33)
    assert cho(lambda: bo.lay("/uavs/thu/state").get("alt") == 33), "máy chủ thôi nghe UAV"
    la(bo.lay("/alerts"), [])

@nhom("uav")
def test_broker_may_go_and_come_back(bo):
    uav = bo.uav()
    bo.broker.tat()
    assert cho(lambda: not bo.lay("/uavs")[0]["online"], 8)
    bo.broker.mo()
    uav.bay(alt=44)
    assert cho(lambda: bo.lay("/uavs")[0]["online"], 20), "máy chủ không tự nối lại broker"


# ---------- WebSocket ----------

@nhom("ws")
def test_sockets_need_a_token(bo):
    for duong in ("/ws", "/ws/camera", "/ws/camera/in"):
        for token in ("", "?token=sai"):
            try:
                bo.may.ws(duong + token).close()
                ma = "được vào"
            except InvalidStatus as e:
                ma = e.response.status_code
            la((duong, ma), (duong, 403))

@nhom("ws")
def test_page_first_hears_how_things_are(bo):
    trang = bo.nghe()
    assert cho(lambda: len(trang.tin) >= 2)
    dau = [t for _, t in trang.tin[:2]]
    la([t["type"] for t in dau], ["status", "camera"])
    la((dau[0]["data"], dau[1]["data"]["on"], dau[1]["data"]["source"]), ({"online": False}, False, None))
    assert dau[1]["data"]["detector"] in (True, False)

@nhom("ws")
def test_page_gets_telemetry(bo):
    trang, uav = bo.nghe(), bo.uav()
    uav.bay(alt=12)
    d = trang.cho("telemetry", lambda d: d["alt"] == 12)
    la((d["state"], d["lat"], d["lon"], "ms" in d), ("IDLE", 21.0639, 105.7879, False))
    la({t["uav"] for _, t in trang.tin}, {"thu"})


# ---------- Lệnh ----------

def lenh(bo, loai, token=None, **params):
    return bo.may.goi("POST", "/uavs/thu/command", {"type": loai, "params": params}, token or bo.token)

@nhom("lenh")
def test_command_needs_a_connected_uav(bo):
    la(lenh(bo, "TAKEOFF"), (409, {"detail": "UAV đang mất kết nối"}))
    la(bo.goi("POST", "/uavs/thu/sim", {"action": "person"}), (409, {"detail": "UAV đang mất kết nối"}))

@nhom("lenh")
def test_command_reaches_the_uav(bo):
    uav = bo.uav()
    ma, d = lenh(bo, "TAKEOFF")
    la(ma, 200)
    assert len(d["cmd_id"]) == 8 and int(d["cmd_id"], 16) >= 0
    tin = uav.cho("command", lambda t: t["cmd_id"] == d["cmd_id"])
    la((set(tin), tin["type"], tin["params"]), ({"cmd_id", "type", "params", "at"}, "TAKEOFF", {}))
    assert isinstance(tin["at"], int) and abs(tin["at"] - uav.dong_ho()) < 700, (tin["at"], uav.dong_ho())

@nhom("lenh")
def test_bad_commands_are_refused(bo):
    uav = bo.uav()
    truoc = len(uav.cua("command"))
    la(lenh(bo, "BAY"), (422, {"detail": "Lệnh không hợp lệ"}))
    for v in ("NaN", "1e999", '"NaN"', '"abc"', "null"):
        than = '{"type": "MANUAL", "params": {"forward": %s}}' % v
        la((v, bo.goi("POST", "/uavs/thu/command", than)[0]), (v, 422))
    la(bo.goi("POST", "/uavs/khac/command", {"type": "LAND"}), (404, {"detail": "Không có UAV này"}))
    time.sleep(0.3)
    la(len(uav.cua("command")), truoc)

@nhom("lenh")
def test_only_one_pilot(bo):
    uav = bo.uav()
    a, b = bo.may.dang_nhap(), bo.may.dang_nhap()
    time.sleep(3.1)                                  # hết quyền của các bài trước
    ma, d = lenh(bo, "MANUAL", a, forward=1)
    la(ma, 200)
    la(uav.cho("command", lambda t: t["cmd_id"] == d["cmd_id"])["params"], {"forward": 1})
    la(lenh(bo, "MANUAL", b, forward=1), (423, {"detail": "Người khác đang lái UAV"}))
    la(lenh(bo, "RTL", b)[0], 200)
    la(lenh(bo, "MANUAL", a, forward=1), (423, {"detail": "Người khác vừa ra lệnh cho UAV"}))
    time.sleep(3.2)
    la(lenh(bo, "MANUAL", a, forward=1)[0], 200)
    la(lenh(bo, "ESTOP", b)[0], 200)

@nhom("lenh")
def test_command_log_shows_the_answer(bo):
    uav, trang = bo.uav(), bo.nghe()
    dau, sau = lenh(bo, "LAND")[1]["cmd_id"], lenh(bo, "RESET")[1]["cmd_id"]
    ds = bo.lay("/commands")
    la(([c["id"] for c in ds[:2]], ds[0]["type"], ds[0]["ok"], ds[0]["reason"]), ([sau, dau], "RESET", None, None))
    assert "MANUAL" not in [c["type"] for c in ds]
    uav.gui("ack", {"cmd_id": dau, "ok": True})
    uav.gui("ack", {"cmd_id": sau, "ok": False, "reason": "Đang bay"})
    la(trang.cho("ack", lambda d: d["cmd_id"] == sau), {"cmd_id": sau, "ok": False, "reason": "Đang bay"})
    la(trang.cho("ack", lambda d: d["cmd_id"] == dau), {"cmd_id": dau, "ok": True, "reason": None})
    la([(c["ok"], c["reason"]) for c in bo.lay("/commands")[:2]], [(0, "Đang bay"), (1, None)])
    la((bo.lay("/commands?limit=-1"), len(bo.lay("/commands?limit=1"))), ([], 1))

@nhom("lenh")
def test_mission_is_assigned(bo):
    uav, trang = bo.uav(), bo.nghe()
    uav.bay(wpCount=0)
    ma_lt = bo.goi("POST", "/missions", {"name": "Cổng bắc", "alt": 12, "points": [DIEM]})[1]["id"]
    ma, d = bo.goi("POST", "/uavs/thu/mission", {"mission_id": ma_lt})
    la((ma, set(d), d["ok"]), (200, {"ok", "cmd_id"}, True))
    tin = uav.cho("mission", lambda t: t["cmd_id"] == d["cmd_id"])
    la((set(tin), tin["alt"], tin["points"]), ({"cmd_id", "alt", "points", "at"}, 12, [DIEM]))
    la(bo.lay("/uavs/thu/state")["mission"], None)   # UAV chưa trả lời
    uav.cuoi["wpCount"] = 1
    uav.gui("ack", {"cmd_id": d["cmd_id"], "ok": True})
    phai = {"id": ma_lt, "name": "Cổng bắc", "points": [DIEM]}
    la(trang.cho("mission"), phai)
    trang.cho("ack", lambda t: t["cmd_id"] == d["cmd_id"])
    la([t["type"] for _, t in trang.tin if t["type"] in ("mission", "ack")], ["mission", "ack"])
    uav.im(); time.sleep(0.5); uav.noi()             # tin wpCount 0 gửi trước đó phải tới xong
    la(bo.goi("POST", "/uavs/thu/mission", {"mission_id": 999}), (404, {"detail": "Không có lộ trình này"}))
    la(bo.goi("POST", "/uavs/thu/mission", {})[0], 422)

@nhom("lenh")
def test_route_survives_a_server_restart_until_the_uav_loses_it(bo):
    uav = bo.uav()
    ma_lt = bo.goi("POST", "/missions", {"name": "Còn giữ", "points": [DIEM]})[1]["id"]
    ma = bo.goi("POST", "/uavs/thu/mission", {"mission_id": ma_lt})[1]["cmd_id"]
    uav.bay(wpCount=1)
    uav.gui("ack", {"cmd_id": ma, "ok": True})
    con = lambda: (bo.lay("/uavs/thu/state")["mission"] or {}).get("name")
    assert cho(lambda: con() == "Còn giữ")
    bo.may.tat(); bo.may.mo(); bo.cho_noi()
    la(con(), "Còn giữ")
    uav.bay(wpCount=0)
    assert cho(lambda: con() is None), "vẫn hiện lộ trình cũ"
    bo.may.tat(); bo.may.mo(); bo.cho_noi()
    la(con(), None)

@nhom("lenh")
def test_situations_only_for_the_virtual_uav(bo):
    uav = bo.uav()
    la(bo.goi("POST", "/uavs/thu/sim", {"action": "person"}), (200, {"ok": True}))
    la(uav.cho("sim"), {"action": "person"})
    la(bo.goi("POST", "/uavs/thu/sim", {"action": "bay"})[0], 422)
    bo.may.tat(); bo.may.mo(UAV_SIM="0"); bo.cho_noi()
    la(bo.lay("/uavs")[0]["sim"], False)
    la(bo.goi("POST", "/uavs/thu/sim", {"action": "person"}),
       (409, {"detail": "Chỉ dùng được khi chạy với UAV ảo"}))


# ---------- Cảnh báo ----------

def su_kien(uav, ma, kind="CRASH", message="UAV bị lật"):
    uav.gui("event", dict(id=ma, kind=kind, level="critical", lat=21, lon=105, message=message))

@nhom("canh_bao")
def test_alert_is_stored_shown_and_confirmed(bo):
    uav, trang = bo.uav(), bo.nghe()
    la(uav.cho("heartbeat"), [])
    su_kien(uav, 7)
    d = trang.cho("alert")
    la(set(d), {"id", "uav", "ts", "kind", "level", "lat", "lon", "message", "acked", "source", "snapshot"})
    la((d["uav"], d["kind"], d["level"], d["lat"], d["lon"], d["message"]),
       ("thu", "CRASH", "critical", 21, 105, "UAV bị lật"))
    la((d["acked"], d["source"], d["snapshot"]), (False, None, False))
    la(bo.lay("/alerts"), [d])
    uav.cho("heartbeat", lambda h: h == [7])
    su_kien(uav, 7)                                  # gửi lại vì chưa nghe báo nhận
    time.sleep(0.5)
    la((len(bo.lay("/alerts")), len(trang.loai("alert"))), (1, 1))

@nhom("canh_bao")
def test_same_person_is_one_alert(bo):
    uav = bo.uav()
    su_kien(uav, 21, "INTRUDER", "Có người"); su_kien(uav, 22, "INTRUDER", "Có người")
    uav.cho("heartbeat", lambda h: 22 in h)
    la([a["source"] for a in bo.lay("/alerts") if a["kind"] == "INTRUDER"], ["pir"])

@nhom("canh_bao")
def test_every_page_hears_an_alert_was_handled(bo):
    trang, ma = bo.nghe(), bo.lay("/alerts")[0]["id"]
    la(bo.goi("POST", f"/alerts/{ma}/ack"), (200, {"ok": True}))
    la(trang.cho("alert_acked"), {"id": ma})
    la([a["acked"] for a in bo.lay("/alerts") if a["id"] == ma], [True])
    la(bo.goi("POST", "/alerts/9999/ack"), (200, {"ok": True}))

@nhom("canh_bao")
def test_alert_limits(bo):
    la([len(bo.lay(f"/alerts?limit={n}")) for n in (-1, 0, 1, 2)], [0, 0, 1, 2])
    la(bo.goi("GET", "/alerts?limit=abc")[0], 422)
    ds = [a["id"] for a in bo.lay("/alerts")]
    la(ds, sorted(ds, reverse=True))

@nhom("canh_bao")
def test_alert_without_picture(bo):
    ma = bo.lay("/alerts")[0]["id"]
    la(bo.goi("GET", f"/alerts/{ma}/snapshot"), (404, {"detail": "Cảnh báo này không có ảnh"}))


# ---------- Chuyến bay ----------

@nhom("chuyen_bay")
def test_flight_is_recorded(bo):
    uav = bo.uav(nhip=None)
    for alt, pin in ((5, 90), (12, 80), (8, 70)):
        uav.bay(state="PATROL", alt=alt, battery=pin)
    uav.bay(state="IDLE", alt=0)
    assert cho(lambda: (bo.lay("/flights") or [{"ended": None}])[0]["ended"])
    f, = bo.lay("/flights")
    la(set(f), {"id", "uav", "started", "ended", "max_alt", "min_battery", "samples"})
    la((f["samples"], f["max_alt"], f["min_battery"], f["uav"]), (3, 12, 70, "thu"))
    vet = bo.lay(f"/flights/{f['id']}/track")
    la([(v["alt"], v["state"]) for v in vet], [(5, "PATROL"), (12, "PATROL"), (8, "PATROL")])
    la(set(vet[0]), {"ts", "lat", "lon", "alt", "speed", "battery", "distance", "state"})
    la(bo.lay("/flights/999/track"), [])

@nhom("chuyen_bay")
def test_flight_continues_after_the_server_is_killed(bo):
    uav = bo.uav(nhip=None)
    truoc = len(bo.lay("/flights"))
    uav.bay(state="PATROL", alt=10); uav.bay(state="PATROL", alt=11)
    assert cho(lambda: len(bo.lay("/flights")) == truoc + 1 and bo.lay("/flights")[0]["samples"] == 2)
    bo.may.tat(); bo.may.mo(); bo.cho_noi()
    f = bo.lay("/flights")
    assert len(f) == truoc + 1 and f[0]["samples"] > 2 and f[0]["ended"] is None, f[:2]


# ---------- Camera ----------

def anh_gia(co):
    return JPEG + os.urandom(co - 2)

@nhom("camera")
def test_pictures_reach_the_viewers(bo):
    trang, nguoi_xem = bo.nghe(), bo.nghe("/ws/camera")
    nguon = bo.nguon(source="webcam")
    d = trang.cho("camera", lambda d: d["on"])
    la(d["source"], "webcam")
    anh = anh_gia(60_000)
    nguon.send(anh)
    assert cho(lambda: nguoi_xem.anh() == [anh]), [len(a) for a in nguoi_xem.anh()]
    vao_sau = bo.nghe("/ws/camera")
    assert cho(lambda: vao_sau.anh() == [anh]), "người vào sau phải chờ ảnh mới"
    nguon.close()
    assert cho(lambda: not trang.loai("camera")[-1]["on"]), "nguồn đã đi mà camera vẫn bận"

@nhom("camera")
def test_odd_data_is_skipped(bo):
    nguoi_xem = bo.nghe("/ws/camera")
    nguon = bo.nguon(source="la-lam")
    la(cho(lambda: bo.nghe().cho("camera")["source"]), "3d")
    vua, sau = anh_gia(500_000), anh_gia(1000)
    for b in (anh_gia(500_001), b"khong phai anh", vua):
        nguon.send(b)
    assert cho(lambda: vua in nguoi_xem.anh()), "ảnh 500 kB phải tới người xem"
    nguon.send(sau)
    assert cho(lambda: sau in nguoi_xem.anh())
    la(len(nguoi_xem.anh()), 2)
    nguon.close()

@nhom("camera")
def test_one_source_at_a_time(bo):
    trang = bo.nghe()
    cho(lambda: not bo.nghe().cho("camera")["on"])
    cu = Nghe(bo.nguon(source="webcam"))
    trang.cho("camera", lambda d: d["source"] == "webcam")
    try:
        bo.nguon(source="video").close()
        ma = "được vào"
    except InvalidStatus as e:
        ma = e.response.status_code
    la(ma, 403)
    moi = bo.nguon(source="video", force=1)
    trang.cho("camera", lambda d: d["source"] == "video")
    assert cho(lambda: cu.ma_dong)
    la(cu.ma_dong, 4409)
    nguoi_xem, anh = bo.nghe("/ws/camera"), anh_gia(2000)
    moi.send(anh)
    assert cho(lambda: anh in nguoi_xem.anh())
    la(trang.loai("camera")[-1]["on"], True)         # nguồn cũ rời đi không được tắt nguồn mới
    moi.close()


# ---------- Nhận diện người ----------

def phat_nguoi(bo):
    """Gửi ảnh có người 10 lần mỗi giây tới khi được bảo dừng."""
    if not bo.nghe().cho("camera")["detector"]:
        raise BoQua("máy chủ này không chạy được mô hình")
    nguon, dung, anh = bo.nguon(source="video", force=1), threading.Event(), (ANH / "nguoi.jpg").read_bytes()

    def gui():
        while not dung.wait(0.1):
            nguon.send(anh)
        nguon.close()
    threading.Thread(target=gui, daemon=True).start()
    return dung

@nhom("nhan_dien")
def test_person_on_the_ground_is_only_drawn(bo):
    bo.uav()
    trang, dung = bo.nghe(), phat_nguoi(bo)
    khung = trang.cho("detection", lambda d: d["boxes"])["boxes"]
    time.sleep(1.5)
    dung.set()
    la((len(khung), len(khung[0])), (1, 5))
    for co, phai in zip(khung[0], (0.4443, 0.5313, 0.1306, 0.2372, 0.9001)):
        assert abs(co - phai) < 0.03, khung
    la(bo.lay("/alerts"), [])                        # UAV đang ở mặt đất

@nhom("nhan_dien")
def test_person_seen_in_flight_is_one_alert_with_picture(bo):
    uav = bo.uav()
    uav.bay(state="PATROL", alt=10)
    cho(lambda: bo.lay("/uavs/thu/state")["state"] == "PATROL")
    trang, dung = bo.nghe(), phat_nguoi(bo)
    d = trang.cho("alert")
    time.sleep(2)
    dung.set()
    la((d["kind"], d["source"], d["snapshot"], d["level"]), ("INTRUDER", "camera", True, "critical"))
    la(len(bo.lay("/alerts")), 1)
    ma, h, anh = bo.may.http("GET", f"/api/alerts/{d['id']}/snapshot", headers={"Authorization": f"Bearer {bo.token}"})
    la((ma, h.get_content_type(), anh[:2]), (200, "image/jpeg", JPEG))


# ---------- Đổi máy chủ trên cùng dữ liệu ----------

def mo_o_thu_muc_co_dau(bo, loai):
    """Một thư mục dự án riêng, tên có dấu và khoảng trắng, dữ liệu nằm đúng chỗ mặc định."""
    goc = Path(bo.tam.name) / "Đồ án UAV"
    if not goc.exists():
        shutil.copytree(SERVER, goc / "server",
                        ignore=shutil.ignore_patterns(".env", ".venv", "*.db*", "__pycache__", "anh-canh-bao"))
        shutil.copytree(GOC / "web" / "dist", goc / "web" / "dist")
        (goc / JAR.relative_to(GOC)).parent.mkdir(parents=True)
        shutil.copy(JAR, goc / JAR.relative_to(GOC))
    bo.may.tat()
    bo.may = MayChu(loai, goc, bo.broker.cong, goc / "server", goc / JAR.relative_to(GOC),
                    DB_PATH=str(goc / "server" / "uav.db"))
    bo.may.mo()

def moi_thu(bo):
    """Mọi dữ liệu mà người dùng thấy lại sau khi mở máy chủ."""
    chuyen = bo.lay("/flights")
    return dict(lo_trinh=bo.lay("/missions"), chuyen=chuyen, vet=[bo.lay(f"/flights/{f['id']}/track") for f in chuyen],
                lenh=bo.lay("/commands"), canh_bao=bo.lay("/alerts"),
                anh=[bo.may.http("GET", f"/api/alerts/{a['id']}/snapshot", headers={"Authorization": f"Bearer {bo.token}"})[2]
                     for a in bo.lay("/alerts") if a["snapshot"]])

@nhom("chung_du_lieu")
def test_data_of_the_other_server_is_used(bo):
    if not JAR.exists():
        raise BoQua("chưa dựng máy chủ Java")
    loai, nhan_dien_duoc = bo.may.loai, bo.nghe().cho("camera")["detector"]
    mo_o_thu_muc_co_dau(bo, "java" if loai == "python" else "python")
    bo._token = None                                 # đăng nhập ở máy chủ kia, từ đây giữ nguyên token đó
    uav = bo.uav(nhip=None)
    ma = bo.goi("POST", "/missions", {"name": "Lộ trình cũ", "alt": 12.5, "points": [DIEM]})[1]["id"]
    bo.goi("POST", "/uavs/thu/mission", {"mission_id": ma})
    for alt in (5, 12.5, 8):
        uav.bay(state="PATROL", alt=alt)
    if nhan_dien_duoc:
        trang, dung = bo.nghe(), phat_nguoi(bo)
        trang.cho("alert", lambda d: d["snapshot"])
        dung.set()
    su_kien(uav, 7)
    uav.cho("heartbeat", lambda h: 7 in h)
    uav.bay(state="IDLE", alt=0)
    assert cho(lambda: bo.lay("/flights")[0]["ended"])
    truoc = moi_thu(bo)
    la([len(truoc[k]) for k in ("lo_trinh", "chuyen", "lenh", "canh_bao", "anh")],
       [1, 1, 1, 1 + nhan_dien_duoc, int(nhan_dien_duoc)])

    mo_o_thu_muc_co_dau(bo, loai)
    la(moi_thu(bo), truoc)
    la(bo.may.http("GET", "/")[0], 200)
    la(bo.nghe().cho("camera")["detector"], nhan_dien_duoc)
    moi = bo.goi("POST", "/missions", {"name": "Lộ trình mới", "points": [DIEM]})[1]["id"]
    assert moi > ma, (ma, moi)                       # ghi tiếp được vào tệp của máy chủ kia


# ---------- Chịu tải ----------

@nhom("tai")
def test_many_readers_at_once(bo):
    uav = bo.uav(nhip=0.1)
    uav.bay(state="PATROL", alt=10)
    bo.goi("POST", "/missions", {"name": "a", "points": [DIEM]})
    duong = ["/uavs", "/alerts", "/missions", "/flights", "/uavs/thu/state"]
    for luong in (2, 5, 10):
        with ThreadPoolExecutor(luong) as nhieu:
            ma = list(nhieu.map(lambda i: bo.goi("GET", duong[i % 5])[0], range(500)))
        la((luong, {m: ma.count(m) for m in set(ma)}), (luong, {200: 500}))

@nhom("tai")
def test_answer_comes_back_fast(bo):
    uav, trang, mat = bo.uav(), bo.nghe(), []
    uav.tra_loi = lambda d: uav.gui("ack", {"cmd_id": d["cmd_id"], "ok": True})
    for _ in range(100):
        bat_dau = time.monotonic()
        ma = lenh(bo, "LAND")[1]["cmd_id"]
        cho(lambda: any(t["type"] == "ack" and t["data"]["cmd_id"] == ma for _, t in trang.tin[-6:]), 3, 0.002)
        mat.append(time.monotonic() - bat_dau)
    uav.tra_loi = None
    p95 = sorted(mat)[94]
    print(f"      (phân vị 95: {p95 * 1000:.0f} ms)")
    assert p95 < 0.5, f"phân vị 95 là {p95:.2f} giây"

@nhom("tai")
def test_five_pages_get_steady_telemetry(bo):
    bo.uav(nhip=1)
    trang = [bo.nghe() for _ in range(5)]
    time.sleep(20)
    for t in trang:
        luc = [g for g, tin in t.tin if tin["type"] == "telemetry"]
        chu_ky = (luc[-1] - luc[0]) / (len(luc) - 1)
        assert 0.9 <= chu_ky <= 1.1, f"chu kỳ {chu_ky:.2f} giây"


# ---------- Chạy ----------

def main():
    loai, chon = sys.argv[1], sys.argv[2:] or list(BAI)
    dat = tong = bo_qua = 0
    for ten in chon:
        try:
            bo, loi = Bo(loai), None
        except Exception as e:
            bo, loi = None, e
        for ham in BAI[ten]:
            tong += 1
            try:
                if loi:
                    raise loi
                ham(bo)
                dat += 1; kq = "ĐẠT  "
            except BoQua as e:
                bo_qua += 1; kq = f"BỎ QUA ({e})"
            except Exception as e:
                kq = "HỎNG "
                print(f"HỎNG  {ten}: {ham.__name__}: {type(e).__name__}: {str(e)[:600]}", flush=True)
                continue
            print(kq, f"{ten}: {ham.__name__}", flush=True)
        if bo:
            bo.dong()
    print(f"{dat}/{tong} đạt" + (f", bỏ qua {bo_qua}" if bo_qua else ""))
    return dat + bo_qua < tong


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] not in ("python", "java") or set(sys.argv[2:]) - set(BAI):
        sys.exit(f"Dùng: python tests/test_hop_dong.py <python|java> [{' | '.join(BAI)}]")
    ma = main()
    sys.stdout.flush()
    os._exit(ma)       # các luồng nghe còn treo không được giữ chương trình lại
