"""Dùng trong GitHub Actions: mở website bằng Chrome để có hình camera, rồi cho UAV bay và thả người.

python kich_ban.py chuan-bi        đăng nhập, mở website, cất cánh; giữ trang mở tới khi có tệp dung.txt
python kich_ban.py tinh-huong      thả một người trước mặt UAV
python kich_ban.py dem-phien       in số phiên đăng nhập trên máy chủ, để biết app đã đăng nhập được chưa
python kich_ban.py kiem-tra        phải có cảnh báo từ camera, kèm ảnh
"""
import json
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

GOC = "http://127.0.0.1:8000"
ANH = Path("anh-ci")
DUNG = ANH / "dung.txt"


def mat_khau():
    for dong in Path("server/.env").read_text(encoding="utf-8").splitlines():
        if dong.startswith("ADMIN_PASS="):
            return dong.split("=", 1)[1].strip()


class May:
    def __init__(self):
        self.token = ""
        self.token = self.goi("/login", {"username": "admin", "password": mat_khau()})["token"]
        self.uav = self.goi("/uavs")[0]["id"]

    def goi(self, duong, than=None):
        r = urllib.request.Request(GOC + "/api" + duong, data=None if than is None else json.dumps(than).encode(),
                                   headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"})
        return json.load(urllib.request.urlopen(r, timeout=10))


def chuan_bi():
    from playwright.sync_api import sync_playwright
    ANH.mkdir(exist_ok=True)
    may = May()
    # Vòng quanh đủ dài để UAV còn bay trong lúc app hoặc desktop khởi động
    diem = [{"lat": 21.0639 + d, "lon": 105.7879 + k} for d, k in
            ((.003, 0), (.003, .003), (0, .003), (0, .0005), (.0028, .0005), (.0028, .0028), (.0002, .0028), (.0002, .001))]
    ma = may.goi("/missions", {"name": "Vòng tuần tra", "alt": 10, "points": diem})["id"]
    with sync_playwright() as p:
        # Máy của GitHub không có card đồ họa nên vẽ 3D bằng CPU
        b = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        g = b.new_page(viewport={"width": 1440, "height": 900})
        g.goto(GOC)
        g.fill("[name=username]", "admin")
        g.fill("[name=password]", mat_khau())
        g.click("button.primary")
        g.wait_for_selector("text=Đang kết nối")
        may.goi(f"/uavs/{may.uav}/mission", {"mission_id": ma})
        time.sleep(1)
        may.goi(f"/uavs/{may.uav}/command", {"type": "TAKEOFF"})
        # Giữ ở Bản đồ: vẽ thêm Cảnh 3D bằng CPU thì camera chỉ còn khoảng 1 ảnh/giây
        g.wait_for_selector(".camera > span", timeout=60000)
        (ANH / "san-sang.txt").write_text("ok")
        n = 0
        while not DUNG.exists() and n < 600:
            if g.locator(".camera i").count():
                g.screenshot(path=str(ANH / "website.png"))
            g.wait_for_timeout(300)
            n += 1
        b.close()


def kiem_tra():
    co = [a for a in May().goi("/alerts") if a["kind"] == "INTRUDER"]
    print(json.dumps(co, ensure_ascii=False))
    assert any(a["snapshot"] and "camera" in a["source"] for a in co), "Camera chưa phát hiện được người"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    viec = sys.argv[1]
    if viec == "chuan-bi":
        chuan_bi()
    elif viec == "tinh-huong":
        may = May()
        may.goi(f"/uavs/{may.uav}/sim", {"action": "person"})
    elif viec == "dem-phien":
        print(sqlite3.connect("server/uav.db").execute("SELECT count(*) FROM sessions").fetchone()[0])
    else:
        kiem_tra()
