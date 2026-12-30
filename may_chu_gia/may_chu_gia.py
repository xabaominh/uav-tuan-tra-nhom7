"""Máy chủ giả để thử app và desktop khi chưa có Wokwi. Theo API-APP.md.

Cài:   pip install aiohttp
Chạy:  python may_chu_gia.py        (tài khoản: admin / admin)
"""
import asyncio, json, math, time
from aiohttp import web, WSMsgType

LO_TRINH = [(21.0637, 105.7876), (21.0641, 105.7876), (21.0641, 105.7882), (21.0637, 105.7882)]
NHA = LO_TRINH[0]
DO_CAO = 15
uav = dict(lat=NHA[0], lon=NHA[1], alt=0.0, roll=0.0, pitch=0.0, heading=0.0, speed=0.0,
           battery=100.0, distance=300.0, state="IDLE")
lai = dict(forward=0, right=0, up=0, yaw=0)
canh_bao, khach = [], set()
diem, dem, luc_lai = 0, 0, 0.0
TOKEN = "token-thu"


async def phat(loai, data):
    for ws in list(khach):
        try:
            await ws.send_str(json.dumps(dict(type=loai, uav="uav1", data=data), ensure_ascii=False))
        except ConnectionError:
            khach.discard(ws)


async def bao(kind, level, message):
    c = dict(id=len(canh_bao) + 1, ts=time.time(), kind=kind, level=level, lat=uav["lat"],
             lon=uav["lon"], message=message, acked=False)
    canh_bao.insert(0, c)
    await phat("alert", c)


def bay_toi(dich, buoc=0.00006):
    dy, dx = dich[0] - uav["lat"], dich[1] - uav["lon"]
    xa = math.hypot(dx, dy)
    uav["heading"] = math.degrees(math.atan2(dx, dy)) % 360
    uav["speed"] = 6.0
    if xa <= buoc:
        uav["lat"], uav["lon"] = dich
        return True
    uav["lat"] += dy / xa * buoc
    uav["lon"] += dx / xa * buoc
    return False


async def mo_phong():
    global diem, dem
    while True:
        await asyncio.sleep(1)
        dem += 1
        s = uav["state"]
        uav["speed"] = 0.0
        uav["distance"] = 200 + 100 * math.sin(dem / 7)
        if s != "IDLE":
            uav["battery"] = max(0, uav["battery"] - 0.2)
        if s == "TAKEOFF":
            uav["alt"] = min(DO_CAO, uav["alt"] + 3)
            if uav["alt"] == DO_CAO:
                uav["state"], diem = "PATROL", 0
        elif s == "PATROL":
            if bay_toi(LO_TRINH[diem]):
                diem += 1
                if diem == 3:
                    await bao("INTRUDER", "critical", "Cảm biến PIR phát hiện chuyển động")
                if diem == len(LO_TRINH):
                    uav["state"] = "RTL"
                    await bao("MISSION_DONE", "info", "Đã bay hết lộ trình")
        elif s == "MANUAL":
            if time.time() - luc_lai < 1:
                g = math.radians(uav["heading"])
                f, r = lai["forward"], lai["right"]
                uav["lat"] += (f * math.cos(g) - r * math.sin(g)) * 0.00004
                uav["lon"] += (f * math.sin(g) + r * math.cos(g)) * 0.00004
                uav["alt"] = max(1, uav["alt"] + lai["up"])
                uav["heading"] = (uav["heading"] + lai["yaw"] * 15) % 360
                uav["speed"] = 4.0 * math.hypot(f, r)
        elif s == "RTL" and bay_toi(NHA):
            uav["state"] = "LAND"
        elif s == "LAND":
            uav["alt"] = max(0, uav["alt"] - 3)
            if uav["alt"] == 0:
                uav["state"] = "IDLE"
        elif s == "EMERGENCY":
            uav["alt"] = 0.0
        if uav["battery"] < 20 and uav["state"] in ("PATROL", "MANUAL"):
            uav["state"] = "RTL"
            await bao("LOW_BATTERY", "warning", "Pin dưới 20%, UAV tự quay về")
        await phat("telemetry", dict(uav, ts=time.time()))


async def lenh(req):
    global luc_lai, diem
    j = await req.json()
    loai, s = j["type"], uav["state"]
    ma = f"c{time.time_ns()}"
    loi = None
    if s == "EMERGENCY" and loai != "RESET":
        loi = "UAV đang ở trạng thái khẩn cấp"
    elif loai == "TAKEOFF":
        if s != "IDLE":
            loi = "UAV đang bay"
        else:
            uav["state"], diem = "TAKEOFF", 0
    elif loai == "RESET":
        if s != "EMERGENCY":
            loi = "UAV không ở trạng thái khẩn cấp"
        else:
            uav["state"] = "IDLE"
    elif loai == "ESTOP":
        uav["state"] = "EMERGENCY"
        await bao("EMERGENCY", "critical", "Người vận hành dừng khẩn cấp")
    elif s == "IDLE":
        loi = "UAV chưa cất cánh"
    elif loai == "MANUAL":
        lai.update(j["params"])
        luc_lai = time.time()
        uav["state"] = "MANUAL"
    elif loai == "START_PATROL" and diem >= len(LO_TRINH):
        loi = "Không còn điểm tuần tra"
    else:
        uav["state"] = {"START_PATROL": "PATROL", "RTL": "RTL", "LAND": "LAND"}[loai]

    async def tra_loi():
        await asyncio.sleep(0.1)
        await phat("ack", dict(cmd_id=ma, ok=loi is None, reason=loi))
    req.app["viec"].add(t := asyncio.create_task(tra_loi()))
    t.add_done_callback(req.app["viec"].discard)
    return web.json_response(dict(cmd_id=ma))


async def dang_nhap(req):
    j = await req.json()
    if (j.get("username"), j.get("password")) != ("admin", "admin"):
        return web.json_response(dict(detail="Sai tài khoản"), status=401)
    return web.json_response(dict(token=TOKEN, username="admin"))


async def xac_nhan(req):
    for c in canh_bao:
        if c["id"] == int(req.match_info["id"]):
            c["acked"] = True
            await phat("alert_acked", dict(id=c["id"]))
    return web.json_response(dict(ok=True))


async def luong(req):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(req)
    khach.add(ws)
    async for m in ws:
        if m.type == WSMsgType.ERROR:
            break
    khach.discard(ws)
    return ws


@web.middleware
async def kiem_tra(req, handler):
    mo = req.path == "/api/login" or req.method == "OPTIONS"
    dung = req.headers.get("Authorization") == f"Bearer {TOKEN}" or req.query.get("token") == TOKEN
    if req.method == "OPTIONS":
        r = web.Response()
    elif mo or dung:
        r = await handler(req)
    else:
        r = web.json_response(dict(detail="Chưa đăng nhập"), status=401)
    if not r.prepared:
        r.headers.update({"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"})
    return r


async def khoi_dong(app):
    app["mp"] = asyncio.create_task(mo_phong())


app = web.Application(middlewares=[kiem_tra])
app["viec"] = set()
app.on_startup.append(khoi_dong)
app.router.add_post("/api/login", dang_nhap)
app.router.add_get("/api/uavs", lambda r: tra([dict(id="uav1", name="UAV 1", online=True)]))
app.router.add_get("/api/uavs/uav1/state", lambda r: tra(dict(uav, ts=time.time(), online=True)))
app.router.add_post("/api/uavs/uav1/command", lenh)
app.router.add_get("/api/alerts", lambda r: tra(canh_bao[:50]))
app.router.add_post("/api/alerts/{id}/ack", xac_nhan)
app.router.add_get("/ws", luong)
app.router.add_route("OPTIONS", "/{x:.*}", lambda r: tra({}))


async def tra(d):
    return web.json_response(d)


if __name__ == "__main__":
    web.run_app(app, port=8000)
