"""Kiểm thử may_chu_gia/may_chu_gia.py, không cần cài aiohttp. Chạy: python tests/test_may_chu_gia.py"""
import asyncio
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

# Thay aiohttp bằng bản tối thiểu, vì bài thử gọi thẳng các hàm chứ không mở cổng mạng
router = SimpleNamespace(add_get=lambda *_: None, add_post=lambda *_: None, add_route=lambda *_: None)
app = type("App", (dict,), {"router": router, "on_startup": []})()
aiohttp = ModuleType("aiohttp")
aiohttp.web = SimpleNamespace(Application=lambda **_: app, middleware=lambda f: f, json_response=lambda d, status=200: d)
aiohttp.WSMsgType = SimpleNamespace(ERROR=0)
sys.modules["aiohttp"] = aiohttp
sys.path.insert(0, str(Path(__file__).parents[1] / "may_chu_gia"))
import may_chu_gia as gia

ngu = asyncio.sleep


class Khach:
    """Một phần mềm đang nối vào /ws."""
    def __init__(self):
        self.ack = []

    async def send_str(self, tin):
        d = gia.json.loads(tin)
        if d["type"] == "ack":
            self.ack.append(d["data"])


async def lenh(loai):
    """Gửi một lệnh, trả về ack."""
    async def json():
        return {"type": loai}
    k = Khach(); gia.khach.add(k)
    await gia.lenh(SimpleNamespace(app=app, json=json))
    while not k.ack:
        await ngu(0)
    return k.ack[0]


async def bay_toi_luc(state):
    viec = asyncio.create_task(gia.mo_phong())
    for _ in range(3000):
        if gia.uav["state"] == state or viec.done():
            break
        await ngu(0)
    return viec


async def test_patrol_after_the_route_is_done():
    await lenh("TAKEOFF"); viec = await bay_toi_luc("RTL")
    ack = await lenh("START_PATROL")
    for _ in range(50): await ngu(0)
    assert not viec.done(), f"mô phỏng dừng hẳn: {viec.exception()!r}"
    assert not ack["ok"] and "điểm tuần tra" in ack["reason"]
    viec.cancel()

async def test_patrol_during_the_next_takeoff():
    await lenh("TAKEOFF"); viec = await bay_toi_luc("RTL")
    gia.uav.update(state="IDLE", alt=0.0); await lenh("TAKEOFF")
    assert (await lenh("START_PATROL"))["ok"]
    for _ in range(50): await ngu(0)
    assert not viec.done(), f"mô phỏng dừng hẳn: {viec.exception()!r}"
    viec.cancel()

async def test_reset_only_in_emergency():
    gia.uav.update(state="PATROL", alt=15.0)
    assert not (await lenh("RESET"))["ok"] and gia.uav["state"] == "PATROL", "đang bay mà bị đưa về chờ"
    await lenh("ESTOP"); assert (await lenh("RESET"))["ok"] and gia.uav["state"] == "IDLE"


if __name__ == "__main__":
    gia.asyncio = SimpleNamespace(sleep=lambda _s: ngu(0), create_task=asyncio.create_task)      # không chờ thời gian thật
    hong = 0
    bai = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for ten, ham in bai:
        app["viec"] = set(); gia.khach.clear(); gia.diem = 0
        gia.uav.update(state="IDLE", alt=0.0, battery=100.0, lat=gia.NHA[0], lon=gia.NHA[1])
        try:
            asyncio.run(ham()); print("ĐẠT  ", ten)
        except Exception as e:
            hong += 1; print("HỎNG ", ten, repr(e))
    print(f"{len(bai) - hong}/{len(bai)} đạt")
    sys.exit(bool(hong))
