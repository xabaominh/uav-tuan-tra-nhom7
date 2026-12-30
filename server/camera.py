"""Luồng camera: một nguồn gửi ảnh JPEG lên, máy chủ phát lại cho mọi phần mềm và tìm người trong ảnh.

Nguồn hiện nay là camera ảo trên website hoặc trong Webots. Camera thật chỉ cần gửi JPEG vào cùng /ws/camera/in.
"""
import asyncio
import time
from collections import deque
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect

ANH_TOI_DA = 500_000      # byte
NHIP_NHAN_DIEN = 0.1      # giây giữa hai lần nhận diện, bằng nhịp ảnh để khung bám sát người
CAN_THAY = 3              # thấy người trong 3 trên 4 lần gần nhất thì báo
CHAC_CHAN = 0.75          # hoặc một lần thấy rõ như thế này, vì máy yếu gửi được ít ảnh
NGUON = ("3d", "webots", "webcam", "video")

try:
    from nhan_dien import NhanDien, ve_khung
    may_nhan_dien = NhanDien()
except Exception as e:  # thiếu thư viện hoặc thiếu tệp mô hình: camera vẫn chạy, chỉ không nhận diện
    may_nhan_dien, ve_khung = None, None
    print(f"Không bật được nhận diện người: {e!r}")

dang_dong = set()         # giữ các việc đóng đang chạy, kẻo Python dọn mất giữa chừng


def dong_ngam(ws, ma):
    """Đóng WebSocket mà không chờ: phía kia bị treo thì đóng xong mất tới 10 giây."""
    async def dong():
        with suppress(Exception):      # phía kia vừa tự đóng
            await ws.close(ma)
    viec = asyncio.create_task(dong())
    dang_dong.add(viec)
    viec.add_done_callback(dang_dong.discard)


class Camera:
    def __init__(self):
        self.khi_thay_nguoi = None     # async (jpeg đã vẽ khung) -> None
        self.phat = None               # async (loại tin, dữ liệu) -> None
        self.nguon = None              # WebSocket đang gửi ảnh
        self.ten_nguon = None
        self.anh, self.so_anh = None, 0
        self.nguoi_xem = {}            # WebSocket -> hàng đợi 1 ảnh

    def trang_thai(self):
        return {"on": self.nguon is not None, "source": self.ten_nguon, "detector": may_nhan_dien is not None}

    async def nhan(self, ws: WebSocket, ten, giu_cho):
        """Nhận ảnh từ nguồn. Mỗi lúc chỉ một nguồn; giu_cho=False nghĩa là giành quyền phát."""
        if self.nguon and giu_cho:
            await ws.close(4409)
            return
        cu, self.nguon, self.ten_nguon = self.nguon, ws, ten if ten in NGUON else "3d"
        if cu:
            dong_ngam(cu, 4409)
        viec = asyncio.create_task(self.nhan_dien_lien_tuc(ws))
        try:
            await ws.accept()
            await self.phat("camera", self.trang_thai())
            while True:
                b = await ws.receive_bytes()
                if self.nguon is not ws:
                    break
                if len(b) > ANH_TOI_DA or b[:2] != b"\xff\xd8":
                    continue
                self.anh, self.so_anh = b, self.so_anh + 1
                for hang in self.nguoi_xem.values():
                    if hang.full():
                        hang.get_nowait()   # người xem chậm thì bỏ ảnh cũ
                    hang.put_nowait(b)
        except (WebSocketDisconnect, KeyError, RuntimeError):
            pass
        finally:
            viec.cancel()
            if self.nguon is ws:
                self.nguon = self.ten_nguon = self.anh = None
                await self.phat("camera", self.trang_thai())

    async def xem(self, ws: WebSocket):
        await ws.accept()
        hang = self.nguoi_xem[ws] = asyncio.Queue(1)
        if self.anh:
            hang.put_nowait(self.anh)

        async def gui():
            while True:
                await ws.send_bytes(await hang.get())

        viec = asyncio.create_task(gui())
        try:
            while True:
                await ws.receive_text()     # chỉ để biết lúc người xem ngắt
        except (WebSocketDisconnect, KeyError):
            pass
        finally:
            viec.cancel()
            del self.nguoi_xem[ws]

    async def nhan_dien_lien_tuc(self, ws):
        if not may_nhan_dien:
            return
        da_xem, gan_day, truoc = 0, deque(maxlen=4), []
        while True:
            bat_dau = time.monotonic()
            if self.nguon is ws and self.anh and self.so_anh != da_xem:
                da_xem, anh = self.so_anh, self.anh
                try:
                    khung = await asyncio.to_thread(may_nhan_dien.tim_nguoi, anh)
                except Exception as e:      # ảnh hỏng, bỏ qua ảnh này
                    print(f"Không nhận diện được ảnh: {e!r}")
                    khung = []
                if khung or truoc:
                    await self.phat("detection", {"boxes": khung})
                truoc = khung
                gan_day.append(bool(khung))
                if khung and (sum(gan_day) >= CAN_THAY or max(k[4] for k in khung) >= CHAC_CHAN):
                    try:
                        await self.khi_thay_nguoi(await asyncio.to_thread(ve_khung, anh, khung))
                    except Exception as e:  # hỏng một lần báo, vẫn phải nhận diện tiếp
                        print(f"Không báo được có người: {e!r}")
            # Nghỉ ít nhất bằng thời gian vừa tính, để máy yếu không bị chiếm hết CPU
            mat = time.monotonic() - bat_dau
            await asyncio.sleep(max(0.01, mat, NHIP_NHAN_DIEN - mat))


camera = Camera()
