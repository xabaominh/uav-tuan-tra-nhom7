"""Nhận diện người trong ảnh bằng YOLOX-Tiny (Apache-2.0) chạy trên CPU qua ONNX Runtime.

Mô hình huấn luyện sẵn trên COCO, tải từ github.com/Megvii-BaseDetection/YOLOX (bản 0.1.1rc0).
"""
import io
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw

MO_HINH = Path(__file__).parent / "mo_hinh" / "yolox_tiny.onnx"
NGUONG = 0.4          # điểm tin cậy tối thiểu
TRUNG = 0.45          # hai khung chồng nhau quá mức này thì coi là một người


class NhanDien:
    def __init__(self, so_luong=2):
        tuy_chon = ort.SessionOptions()
        tuy_chon.intra_op_num_threads = so_luong
        self.phien = ort.InferenceSession(str(MO_HINH), tuy_chon, providers=["CPUExecutionProvider"])
        vao = self.phien.get_inputs()[0]
        self.ten, self.canh = vao.name, vao.shape[2]
        luoi, buoc = [], []
        for b in (8, 16, 32):
            m = self.canh // b
            y, x = np.mgrid[:m, :m]
            luoi.append(np.stack([x, y], -1).reshape(-1, 2))
            buoc.append(np.full((m * m, 1), b))
        self.luoi, self.buoc = np.concatenate(luoi), np.concatenate(buoc)

    def tim_nguoi(self, jpeg: bytes):
        """Trả về [[x, y, rộng, cao, điểm], ...], bốn số đầu tính theo tỉ lệ 0..1 của ảnh."""
        anh = Image.open(io.BytesIO(jpeg)).convert("RGB")
        rong, cao = anh.size
        ti_le = self.canh / max(rong, cao)
        w, h = round(rong * ti_le), round(cao * ti_le)
        khung = np.full((self.canh, self.canh, 3), 114, np.uint8)
        khung[:h, :w] = np.asarray(anh.resize((w, h), Image.BILINEAR))
        dau_vao = khung[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32)  # RGB sang BGR
        ra = self.phien.run(None, {self.ten: dau_vao})[0][0]

        diem = ra[:, 4] * ra[:, 5]                                    # lớp 0 của COCO là người
        chon = (diem > NGUONG) & (ra[:, 5:].argmax(1) == 0)
        if not chon.any():
            return []
        tam = (ra[chon, :2] + self.luoi[chon]) * self.buoc[chon]
        co = np.exp(ra[chon, 2:4]) * self.buoc[chon]
        khung_nguoi = np.hstack([tam - co / 2, tam + co / 2])
        kq = []
        for i in bo_trung(khung_nguoi, diem[chon]):
            x1, y1 = np.clip(khung_nguoi[i, :2] / (w, h), 0, 1)
            x2, y2 = np.clip(khung_nguoi[i, 2:] / (w, h), 0, 1)
            kq.append([round(float(v), 4) for v in (x1, y1, x2 - x1, y2 - y1, diem[chon][i])])
        return kq


def bo_trung(k, diem):
    """Giữ khung điểm cao nhất trong mỗi nhóm khung chồng nhau."""
    con, giu = list(np.argsort(-diem)), []
    dien_tich = (k[:, 2] - k[:, 0]) * (k[:, 3] - k[:, 1])
    while con:
        i = con.pop(0)
        giu.append(i)
        if not con:
            break
        j = np.array(con)
        giao = np.clip(np.minimum(k[i, 2:], k[j, 2:]) - np.maximum(k[i, :2], k[j, :2]), 0, None).prod(1)
        con = list(j[giao / (dien_tich[i] + dien_tich[j] - giao) < TRUNG])
    return giu


def ve_khung(jpeg: bytes, khung):
    anh = Image.open(io.BytesIO(jpeg)).convert("RGB")
    rong, cao = anh.size
    ve = ImageDraw.Draw(anh)
    for x, y, w, h, diem in khung:
        ve.rectangle((x * rong, y * cao, (x + w) * rong, (y + h) * cao), outline=(220, 30, 30), width=3)
        ve.text((x * rong, max(0, y * cao - 12)), f"{diem:.0%}", fill=(220, 30, 30))
    ra = io.BytesIO()
    anh.save(ra, "JPEG", quality=85)
    return ra.getvalue()
