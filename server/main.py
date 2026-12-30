"""Máy chủ UAV tuần tra: REST + WebSocket cho web/app/desktop, MQTT với UAV, SQLite để lưu trữ.

Chạy:  uvicorn main:app --host 0.0.0.0 --port 8000
Mô tả API: xem ../API-APP.md
"""
import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
import time
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

import paho.mqtt.client as mqtt
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, FiniteFloat

from camera import camera, dong_ngam

HERE = Path(__file__).parent


def load_env():
    path = HERE / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


load_env()
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "")
UAV_ID = os.getenv("UAV_ID", "")
UAV_NAME = os.getenv("UAV_NAME") or UAV_ID
DB_PATH = os.getenv("DB_PATH", str(HERE / "uav.db"))
SNAP_DIR = Path(DB_PATH).parent / "anh-canh-bao"
SIM = os.getenv("UAV_SIM") == "1"     # UAV ảo trong mo_phong/, nhận thêm lệnh giả lập tình huống
if not ADMIN_PASS or not UAV_ID:
    raise SystemExit("Thiếu ADMIN_PASS hoặc UAV_ID. Hãy sao chép .env.example thành .env rồi điền.")

TOKEN_TTL = 7 * 86400
OFFLINE_AFTER = float(os.getenv("OFFLINE_AFTER", "10"))   # giây không có telemetry thì coi là mất kết nối
MANUAL_LOCK = 5         # giây giữ quyền lái sau lệnh lái tay cuối cùng
OVERRIDE_LOCK = 3       # giây chặn lái tay sau khi phiên khác ra lệnh
HEARTBEAT = 2           # giây giữa hai nhịp báo cho UAV biết máy chủ còn sống
RESUME_FLIGHT = 120     # giây: máy chủ mở lại hoặc UAV có sóng lại trong khoảng này thì nối tiếp chuyến bay đang dở
INTRUDER_MERGE = 30     # giây: PIR và camera cùng thấy người thì chỉ là một cảnh báo
COMMANDS = {"TAKEOFF", "START_PATROL", "RTL", "LAND", "ESTOP", "RESET", "MANUAL"}

# ---------- Cơ sở dữ liệu ----------

db = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS current_mission(id INTEGER PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS password_mark (id INTEGER PRIMARY KEY, salt BLOB, mark BLOB);
CREATE TABLE IF NOT EXISTS missions (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, alt REAL NOT NULL, points TEXT NOT NULL, created REAL);
CREATE TABLE IF NOT EXISTS flights (id INTEGER PRIMARY KEY, uav TEXT, started REAL, ended REAL);
CREATE TABLE IF NOT EXISTS telemetry (
  flight_id INTEGER REFERENCES flights(id), ts REAL, lat REAL, lon REAL, alt REAL,
  speed REAL, battery REAL, distance REAL, state TEXT);
CREATE INDEX IF NOT EXISTS telemetry_flight ON telemetry(flight_id, ts);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, uav TEXT, ts REAL, kind TEXT, level TEXT, lat REAL, lon REAL,
  message TEXT, acked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS commands (
  id TEXT PRIMARY KEY, uav TEXT, ts REAL, username TEXT, type TEXT, ok INTEGER, reason TEXT);
""")
# Cột thêm từ khi có camera. Cơ sở dữ liệu tạo trước đó thì bổ sung
if "source" not in {c["name"] for c in db.execute("PRAGMA table_info(alerts)")}:
    db.execute("ALTER TABLE alerts ADD COLUMN source TEXT")
    db.execute("ALTER TABLE alerts ADD COLUMN snapshot TEXT")
SNAP_DIR.mkdir(exist_ok=True)
# Chương trình khác đang giữ tệp thì chỉ chờ chút ít: máy chủ chạy một luồng, chờ lâu thì mọi lệnh và số liệu đứng theo
db.execute("PRAGMA busy_timeout = 200")


def rows(sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


@contextmanager
def best_effort(what):
    """Không ghi được cơ sở dữ liệu thì chỉ mất phần lưu trữ, lệnh và số liệu trực tiếp vẫn phải đi tiếp."""
    try:
        yield
    except sqlite3.Error as e:
        print(f"Không ghi được {what}: {e!r}")


def alert_json(row):
    return {**row, "acked": bool(row["acked"]), "snapshot": bool(row["snapshot"])}


# ---------- Trạng thái đang chạy ----------

class Live:
    state: dict = {}          # telemetry mới nhất
    last_seen = 0.0
    uav_ms = None             # đồng hồ của UAV (ms từ lúc mở máy) trong telemetry mới nhất
    declared = False          # giá trị online gần nhất từ chủ đề status
    announced = False         # giá trị online đã báo cho các phần mềm
    flight_id = None
    mission = None            # lộ trình UAV đã nhận gần nhất, để website mở lại vẫn vẽ được
    assigning: dict = {}      # cmd_id -> lộ trình đang chờ UAV trả lời
    sockets: set = set()
    pilot = None              # token đang giữ quyền lái
    pilot_until = 0.0
    commander = None          # token vừa ra lệnh không phải lái tay
    commander_until = 0.0
    intruder = (None, 0.0)    # id và lần thấy gần nhất của cảnh báo có người

    def __init__(self):
        self.unsaved = {}                   # id -> cảnh báo chưa ghi được vì cơ sở dữ liệu bận
        self.events = deque(maxlen=16)      # các cảnh báo UAV vừa gửi, để báo đã nhận và bỏ bản gửi lại

    def online(self):
        return self.declared and time.time() - self.last_seen < OFFLINE_AFTER


live = Live()


async def broadcast(kind, data):
    text = json.dumps({"type": kind, "uav": UAV_ID, "data": data}, ensure_ascii=False)
    for ws in list(live.sockets):
        try:
            await asyncio.wait_for(ws.send_text(text), 2)
        except Exception:
            live.sockets.discard(ws)
            dong_ngam(ws, 1013)       # để trang biết mà nối lại, thay vì đứng im


async def announce_status():
    if live.online() != live.announced:
        live.announced = live.online()
        await broadcast("status", {"online": live.announced})


def close_lost_flight(now):
    """UAV mất liên lạc quá lâu thì chuyến bay kết thúc ở mẫu cuối, giống lúc máy chủ khởi động lại."""
    last = rows("SELECT MAX(ts) AS ts FROM telemetry WHERE flight_id=?", live.flight_id)[0]["ts"]
    if last and now - last > RESUME_FLIGHT:
        db.execute("UPDATE flights SET ended=? WHERE id=?", (last, live.flight_id))
        live.flight_id = None


def store_telemetry(d):
    """Mỗi lần cất cánh tới lúc về IDLE là một chuyến bay."""
    if live.flight_id:
        close_lost_flight(d["ts"])
    if d["state"] == "IDLE":
        if live.flight_id:
            db.execute("UPDATE flights SET ended=? WHERE id=?", (d["ts"], live.flight_id))
            live.flight_id = None
        return
    if not live.flight_id:
        if d["state"] == "EMERGENCY":      # dừng khẩn cấp khi còn ở mặt đất, UAV chưa bay
            return
        live.flight_id = db.execute(
            "INSERT INTO flights(uav, started) VALUES (?,?)", (UAV_ID, d["ts"])).lastrowid
    db.execute("INSERT INTO telemetry VALUES (?,?,?,?,?,?,?,?,?)",
               (live.flight_id, d["ts"], d["lat"], d["lon"], d["alt"], d.get("speed"),
                d.get("battery"), d.get("distance"), d["state"]))


def find_alert(alert_id):
    if alert_id in live.unsaved:
        return live.unsaved[alert_id]
    found = rows("SELECT * FROM alerts WHERE id=?", alert_id)
    return found[0] if found else None


def store_alert(row):
    """Giữ trong bộ nhớ tới khi ghi được, vì UAV gửi mỗi cảnh báo có một lần."""
    live.unsaved[row["id"]] = row
    flush_alerts()


def flush_alerts():
    with best_effort("cảnh báo, sẽ ghi lại sau"):
        for alert_id, row in list(live.unsaved.items()):
            db.execute(f"INSERT OR REPLACE INTO alerts({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                       tuple(row.values()))
            del live.unsaved[alert_id]


def save_alert(kind, level, lat, lon, message, source=None, snapshot=None):
    last = rows("SELECT COALESCE(MAX(id), 0) AS id FROM alerts")[0]["id"]
    alert_id = max(last, *live.unsaved, 0) + 1
    store_alert(dict(id=alert_id, uav=UAV_ID, ts=time.time(), kind=kind, level=level, lat=lat, lon=lon,
                     message=message, acked=0, source=source, snapshot=snapshot))
    return alert_id


def report_intruder(source, level, lat, lon, message, snapshot=None):
    """PIR và camera thấy cùng một người thì gộp vào một cảnh báo, giữ ảnh đầu tiên.
    Trả về id nếu có gì mới để báo."""
    now = time.time()
    alert_id, seen = live.intruder
    if alert_id is None or now - seen > INTRUDER_MERGE:
        alert_id = save_alert("INTRUDER", level, lat, lon, message, source, snapshot)
        live.intruder = (alert_id, now)
        return alert_id
    live.intruder = (alert_id, now)
    old = find_alert(alert_id)
    both = old["source"] if source in old["source"] else "pir+camera"
    if both != old["source"] or (snapshot and not old["snapshot"]):
        store_alert({**old, "source": both, "snapshot": old["snapshot"] or snapshot})
        return alert_id


async def send_alert(alert_id):
    if alert_id:
        await broadcast("alert", alert_json(find_alert(alert_id)))


async def on_camera_person(jpeg):
    """Camera thấy người. Chỉ báo khi UAV đang bay, giống quy tắc của PIR trên firmware."""
    s = live.state
    if not live.online() or s.get("state") in (None, "IDLE", "EMERGENCY"):
        return
    alert_id, seen = live.intruder
    name = None
    fresh = alert_id is None or time.time() - seen > INTRUDER_MERGE
    if fresh or not find_alert(alert_id)["snapshot"]:
        name = f"{int(time.time())}-{secrets.token_hex(4)}.jpg"
        try:
            (SNAP_DIR / name).write_bytes(jpeg)
        except OSError as e:          # không có ảnh thì vẫn phải báo có người
            print(f"Không lưu được ảnh cảnh báo: {e!r}")
            name = None
    await send_alert(report_intruder("camera", "critical", s["lat"], s["lon"],
                                     "Camera phát hiện người trong khu vực tuần tra", name))


async def on_uav_message(tail, d):
    now = time.time()
    if tail == "telemetry":
        d = {**d, "ts": now, "lat": float(d["lat"]), "lon": float(d["lon"]),
             "alt": float(d["alt"]), "state": str(d["state"])}
        live.uav_ms = int(d.pop("ms")) if "ms" in d else None
        live.state, live.last_seen, live.declared = d, now, True
        with best_effort("dữ liệu bay"):
            store_telemetry(d)
        if live.mission and d.get("wpCount") == 0:      # UAV vừa khởi động lại nên không còn lộ trình
            live.mission = None
            with best_effort("lộ trình đang giao"):
                db.execute("DELETE FROM current_mission")
        await announce_status()
        await broadcast("telemetry", d)
    elif tail == "event":
        alert = (str(d["level"]), float(d["lat"]), float(d["lon"]), str(d["message"]))
        again = "id" in d and d in live.events       # UAV gửi lại vì chưa nghe báo nhận
        alert_id = None
        if not again:
            alert_id = report_intruder("pir", *alert) if d["kind"] == "INTRUDER" else save_alert(str(d["kind"]), *alert)
            if "id" in d:
                live.events.append(d)
        if "id" in d:
            send_heartbeat()
        await send_alert(alert_id)
    elif tail == "status":
        live.declared = bool(d["online"])
        await announce_status()
    elif tail == "ack":
        ok, reason = bool(d["ok"]), d.get("reason")
        with best_effort("kết quả lệnh"):
            db.execute("UPDATE commands SET ok=?, reason=? WHERE id=?", (ok, reason, str(d["cmd_id"])))
        mission = live.assigning.pop(d["cmd_id"], None)
        if mission and ok:
            live.mission = mission
            with best_effort("lộ trình đang giao"):
                db.execute("INSERT OR REPLACE INTO current_mission VALUES (1, ?)", (json.dumps(mission),))
            await broadcast("mission", mission)
        await broadcast("ack", {"cmd_id": d["cmd_id"], "ok": ok, "reason": reason})


async def handle_raw(topic, payload):
    try:
        await on_uav_message(topic.rsplit("/", 1)[-1], json.loads(payload))
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"Bỏ qua bản tin sai định dạng ở {topic}: {e!r}")
    except sqlite3.Error as e:
        print(f"Không đọc được cơ sở dữ liệu nên bỏ qua bản tin ở {topic}: {e!r}")


# ---------- MQTT ----------

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"server-{secrets.token_hex(4)}")


def start_mqtt(loop):
    if os.getenv("MQTT_USER"):
        client.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASS"))
    if os.getenv("MQTT_TLS") == "1":
        client.tls_set()

    def on_connect(c, _userdata, _flags, reason, _props):
        print("MQTT:", reason)
        if not reason.is_failure:
            c.subscribe([(f"uav/{UAV_ID}/{t}", 1) for t in ("telemetry", "event", "status", "ack")])

    client.on_connect = on_connect
    client.on_message = lambda _c, _u, m: asyncio.run_coroutine_threadsafe(
        handle_raw(m.topic, m.payload), loop)
    client.connect_async(os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883")), 30)
    client.loop_start()


def send_to_uav(tail, body, username):
    """Gửi xuống UAV và ghi nhật ký. Kết quả thật đến sau qua bản tin ack."""
    if not live.online() or not client.is_connected():
        raise HTTPException(409, "UAV đang mất kết nối")
    cmd_id = secrets.token_hex(4)
    # Lệnh lái tay gửi 5 lần mỗi giây nên không ghi vào nhật ký
    if body.get("type") != "MANUAL":
        with best_effort("nhật ký lệnh"):
            db.execute("INSERT INTO commands(id, uav, ts, username, type) VALUES (?,?,?,?,?)",
                       (cmd_id, UAV_ID, time.time(), username, body.get("type", "MISSION")))
    # Mạng nghẽn có thể giữ lệnh lại rồi mới chuyển đi. UAV không biết giờ thật, nên ghi giờ gửi theo đồng hồ
    # của chính nó để nó bỏ lệnh tới quá muộn
    if live.uav_ms is not None:
        body = {**body, "at": live.uav_ms + round((time.time() - live.last_seen) * 1000)}
    qos = 0 if body.get("type") == "MANUAL" else 1
    client.publish(f"uav/{UAV_ID}/{tail}", json.dumps({"cmd_id": cmd_id, **body}), qos=qos)
    return cmd_id


def send_heartbeat():
    """Báo cho UAV biết máy chủ còn sống, kèm id các cảnh báo đã nhận để nó thôi gửi lại."""
    if client.is_connected():
        client.publish(f"uav/{UAV_ID}/heartbeat", json.dumps([e["id"] for e in live.events]))


async def beat():
    """Gửi nhịp, ghi nốt cảnh báo còn đợi, và xem UAV còn liên lạc không."""
    send_heartbeat()
    flush_alerts()
    if live.flight_id:
        with best_effort("lúc kết thúc chuyến bay"):
            close_lost_flight(time.time())
    await announce_status()


def end_sessions_of_old_password():
    """Đổi ADMIN_PASS rồi mở lại máy chủ thì phiên đăng nhập bằng mật khẩu cũ phải hết hiệu lực."""
    found = rows("SELECT salt, mark FROM password_mark")
    salt = found[0]["salt"] if found else secrets.token_bytes(16)
    mark = hashlib.scrypt(ADMIN_PASS.encode(), salt=salt, n=2**14, r=8, p=1)
    if not found or found[0]["mark"] != mark:
        db.execute("DELETE FROM sessions")
        db.execute("INSERT OR REPLACE INTO password_mark VALUES (1, ?, ?)", (salt, mark))


@asynccontextmanager
async def lifespan(_app):
    end_sessions_of_old_password()
    # Chuyến bay còn dở từ lần chạy trước: mới đây thì nối tiếp, cũ thì đóng lại
    recent = rows("SELECT f.id FROM flights f JOIN telemetry t ON t.flight_id=f.id WHERE f.ended IS NULL"
                  " GROUP BY f.id HAVING MAX(t.ts)>? ORDER BY f.id DESC LIMIT 1", time.time() - RESUME_FLIGHT)
    live.flight_id = recent[0]["id"] if recent else None
    saved = rows("SELECT data FROM current_mission")
    live.mission = json.loads(saved[0]["data"]) if saved else None
    db.execute("UPDATE flights SET ended=COALESCE("
               "(SELECT MAX(ts) FROM telemetry WHERE flight_id=flights.id), started) WHERE ended IS NULL AND id IS NOT ?", (live.flight_id,))
    camera.phat, camera.khi_thay_nguoi = broadcast, on_camera_person
    start_mqtt(asyncio.get_running_loop())

    async def watchdog():
        while True:
            await asyncio.sleep(HEARTBEAT)
            await beat()

    task = asyncio.create_task(watchdog())
    yield
    task.cancel()
    client.loop_stop()


app = FastAPI(title="UAV tuần tra thông minh", lifespan=lifespan)
# Dùng token trong header, không dùng cookie, nên cho phép mọi nguồn gọi API
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RequestValidationError)
async def invalid_data(_request, e):
    # Không gửi lại giá trị sai như mặc định của FastAPI: NaN không viết được vào JSON nên thành lỗi 500
    return JSONResponse({"detail": [{k: d[k] for k in ("type", "loc", "msg")} for d in e.errors()]}, 422)


# ---------- Đăng nhập ----------


def find_session(token):
    found = rows("SELECT * FROM sessions WHERE token=? AND expires>?", token or "", time.time())
    return found[0] if found else None


async def session(authorization: str = Header("")):
    s = find_session(authorization.removeprefix("Bearer "))
    if not s:
        raise HTTPException(401, "Cần đăng nhập")
    return s


def check_uav(uav_id: str):
    if uav_id != UAV_ID:
        raise HTTPException(404, "Không có UAV này")


class Login(BaseModel):
    username: str
    password: str


@app.post("/api/login")
async def login(body: Login):
    ok = secrets.compare_digest(body.username.encode(), ADMIN_USER.encode())
    ok &= secrets.compare_digest(body.password.encode(), ADMIN_PASS.encode())
    if not ok:
        await asyncio.sleep(1)  # làm chậm việc dò mật khẩu
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
    db.execute("INSERT INTO sessions VALUES (?,?,?)", (token, ADMIN_USER, time.time() + TOKEN_TTL))
    return {"token": token, "username": ADMIN_USER}


@app.post("/api/logout")
async def logout(s=Depends(session)):
    db.execute("DELETE FROM sessions WHERE token=?", (s["token"],))
    return {"ok": True}


# ---------- UAV ----------

class Command(BaseModel):
    type: str
    params: dict[str, FiniteFloat] = {}      # NaN lọt xuống UAV thì thành tiến hết cỡ


class MissionRef(BaseModel):
    mission_id: int


@app.get("/api/uavs")
async def uavs(_=Depends(session)):
    return [{"id": UAV_ID, "name": UAV_NAME, "online": live.online(), "sim": SIM}]


@app.get("/api/uavs/{uav_id}/state", dependencies=[Depends(check_uav)])
async def uav_state(_=Depends(session)):
    return {**live.state, "online": live.online(), "mission": live.mission}


@app.post("/api/uavs/{uav_id}/command", dependencies=[Depends(check_uav)])
async def command(body: Command, s=Depends(session)):
    if body.type not in COMMANDS:
        raise HTTPException(422, "Lệnh không hợp lệ")
    now = time.time()
    if body.type == "MANUAL":
        # Phím lái đang giữ ở máy khác không được ghi đè lệnh như Quay về, Hạ cánh
        if live.commander not in (None, s["token"]) and now < live.commander_until:
            raise HTTPException(423, "Người khác vừa ra lệnh cho UAV")
        if live.pilot not in (None, s["token"]) and now < live.pilot_until:
            raise HTTPException(423, "Người khác đang lái UAV")
        live.pilot, live.pilot_until = s["token"], now + MANUAL_LOCK
    cmd_id = send_to_uav("command", {"type": body.type, "params": body.params}, s["username"])
    if body.type != "MANUAL":
        live.pilot = None
        live.commander, live.commander_until = s["token"], now + OVERRIDE_LOCK
    return {"cmd_id": cmd_id}


@app.post("/api/uavs/{uav_id}/mission", dependencies=[Depends(check_uav)])
async def assign_mission(body: MissionRef, s=Depends(session)):
    found = rows("SELECT * FROM missions WHERE id=?", body.mission_id)
    if not found:
        raise HTTPException(404, "Không có lộ trình này")
    m = found[0]
    cmd_id = send_to_uav("mission", {"alt": m["alt"], "points": json.loads(m["points"])}, s["username"])
    live.assigning[cmd_id] = {"id": m["id"], "name": m["name"], "points": json.loads(m["points"])}
    return {"ok": True, "cmd_id": cmd_id}


class Situation(BaseModel):
    action: Literal["person", "obstacle", "low_battery", "wind", "gps_lost", "clear"]


@app.post("/api/uavs/{uav_id}/sim", dependencies=[Depends(check_uav)])
async def simulate(body: Situation, _=Depends(session)):
    """Tạo tình huống quanh UAV ảo để demo. UAV trên Wokwi thì chỉnh cảm biến ngay trên mạch."""
    if not SIM:
        raise HTTPException(409, "Chỉ dùng được khi chạy với UAV ảo")
    if not live.online() or not client.is_connected():
        raise HTTPException(409, "UAV đang mất kết nối")
    client.publish(f"uav/{UAV_ID}/sim", json.dumps({"action": body.action}), qos=1)
    return {"ok": True}


# ---------- Lộ trình ----------

class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Mission(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    alt: float = Field(10, ge=3, le=50)
    points: list[Point] = Field(min_length=1, max_length=16)


@app.get("/api/missions")
async def missions(_=Depends(session)):
    return [{**m, "points": json.loads(m["points"])} for m in rows("SELECT * FROM missions ORDER BY id DESC")]


@app.post("/api/missions")
async def create_mission(m: Mission, _=Depends(session)):
    points = json.dumps([p.model_dump() for p in m.points])
    cur = db.execute("INSERT INTO missions(name, alt, points, created) VALUES (?,?,?,?)",
                     (m.name, m.alt, points, time.time()))
    return {"id": cur.lastrowid}


@app.delete("/api/missions/{mission_id}")
async def delete_mission(mission_id: int, _=Depends(session)):
    db.execute("DELETE FROM missions WHERE id=?", (mission_id,))
    return {"ok": True}


# ---------- Cảnh báo và lịch sử ----------

@app.get("/api/alerts")
async def alerts(limit: int = 50, _=Depends(session)):
    limit = max(0, min(limit, 500))
    saved = {a["id"]: a for a in rows("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", limit)}
    return [alert_json(a) for _, a in sorted({**saved, **live.unsaved}.items(), reverse=True)][:limit]


@app.post("/api/alerts/{alert_id}/ack")
async def ack_alert(alert_id: int, _=Depends(session)):
    alert = find_alert(alert_id)
    if alert:
        store_alert({**alert, "acked": 1})
        await broadcast("alert_acked", {"id": alert_id})
    return {"ok": True}


@app.get("/api/alerts/{alert_id}/snapshot")
async def alert_snapshot(alert_id: int, _=Depends(session)):
    found = rows("SELECT snapshot FROM alerts WHERE id=?", alert_id)
    if not found or not found[0]["snapshot"] or not (SNAP_DIR / found[0]["snapshot"]).exists():
        raise HTTPException(404, "Cảnh báo này không có ảnh")
    return FileResponse(SNAP_DIR / found[0]["snapshot"], media_type="image/jpeg")


@app.get("/api/flights")
async def flights(_=Depends(session)):
    return rows("SELECT f.*, MAX(t.alt) AS max_alt, MIN(t.battery) AS min_battery, COUNT(t.ts) AS samples"
                " FROM flights f LEFT JOIN telemetry t ON t.flight_id=f.id"
                " GROUP BY f.id ORDER BY f.id DESC LIMIT 100")


@app.get("/api/flights/{flight_id}/track")
async def track(flight_id: int, _=Depends(session)):
    return rows("SELECT ts, lat, lon, alt, speed, battery, distance, state FROM telemetry"
                " WHERE flight_id=? ORDER BY ts", flight_id)


@app.get("/api/commands")
async def commands(limit: int = 50, _=Depends(session)):
    return rows("SELECT * FROM commands ORDER BY ts DESC LIMIT ?", max(0, min(limit, 500)))


@app.websocket("/ws")
async def ws(sock: WebSocket, token: str = ""):
    if not find_session(token):
        await sock.close(4401)
        return
    await sock.accept()
    await sock.send_text(json.dumps({"type": "status", "uav": UAV_ID, "data": {"online": live.online()}}))
    await sock.send_text(json.dumps({"type": "camera", "uav": UAV_ID, "data": camera.trang_thai()}))
    live.sockets.add(sock)
    try:
        while True:
            await sock.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        live.sockets.discard(sock)


@app.websocket("/ws/camera/in")
async def camera_in(sock: WebSocket, token: str = "", source: str = "3d", force: int = 0):
    """Nguồn gửi từng ảnh JPEG. force=1 để giành quyền phát từ nguồn đang chạy."""
    if not find_session(token):
        await sock.close(4401)
        return
    await camera.nhan(sock, source, giu_cho=not force)


@app.websocket("/ws/camera")
async def camera_out(sock: WebSocket, token: str = ""):
    if not find_session(token):
        await sock.close(4401)
        return
    await camera.xem(sock)


# Website đã build nằm ở web/dist, máy chủ phục vụ luôn tại địa chỉ gốc
DIST = HERE.parent / "web" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True))
