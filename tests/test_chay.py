"""Kiểm thử phần cài thư viện của chay.py. Không cài gì thật, không cần mạng. Chạy: python tests/test_chay.py"""
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1]))
import chay


class May:
    """Một máy giả: ghi lại môi trường được tạo và các tệp thư viện được cài."""
    def __init__(self, thu_muc):
        self.moi_truong = Path(thu_muc) / "venv"
        self.tao, self.cai, self.hong = 0, [], set()
        chay.MOI_TRUONG, chay.PYTHON = self.moi_truong, self.moi_truong / "python"
        chay.venv = SimpleNamespace(create=self.tao_moi_truong)
        chay.subprocess = SimpleNamespace(run=self.pip)
        self.python((3, 13))

    def python(self, ban):
        chay.sys = SimpleNamespace(version_info=ban)

    def tao_moi_truong(self, thu_muc, with_pip, clear):
        shutil.rmtree(thu_muc, ignore_errors=True)
        thu_muc.mkdir(); chay.PYTHON.touch()
        self.tao += 1

    def pip(self, lenh):
        ten = Path(lenh[-1])
        ten = "camera" if "camera" in ten.name else ten.parent.name
        self.cai.append(ten)
        return SimpleNamespace(returncode=int(ten in self.hong))

    def mo(self):
        """Bấm đúp CHAY-DEMO.bat. Trả về (có tạo lại môi trường không, đã cài những gì)."""
        truoc, self.cai = self.tao, []
        chay.cai_thu_vien()
        return self.tao > truoc, self.cai


MAT_MANG = {"server", "mo_phong", "camera"}


def test_installs_once(may):
    assert may.mo() == (True, ["server", "mo_phong", "camera"])
    may.hong = MAT_MANG
    assert may.mo() == (False, [])

def test_camera_failure_keeps_working_libraries(may):
    may.hong = {"camera"}; may.mo()
    may.hong = MAT_MANG                              # lần sau mở khi không có mạng
    assert may.mo() == (False, ["camera"])

def test_camera_is_retried_until_installed(may):
    may.hong = {"camera"}; may.mo(); may.mo()
    may.hong = set()
    assert may.mo() == (False, ["camera"])
    assert may.mo() == (False, [])

def test_other_python_rebuilds_to_get_camera(may):
    may.python((3, 15)); may.hong = {"camera"}; may.mo()
    may.python((3, 14)); may.hong = set()            # cài thêm Python 3.14 như chương trình nhắc
    assert may.mo() == (True, ["server", "mo_phong", "camera"])

def test_missing_required_library_stops(may):
    may.hong = {"mo_phong"}
    for _ in range(2):
        try:
            may.mo(); assert False, "thiếu thư viện bắt buộc mà vẫn chạy"
        except SystemExit:
            pass
    may.hong = set()
    assert may.mo()[0]


if __name__ == "__main__":
    hong = 0
    bai = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for ten, ham in bai:
        with tempfile.TemporaryDirectory() as thu_muc:
            try:
                ham(May(thu_muc)); print("ĐẠT  ", ten)
            except (Exception, SystemExit) as e:
                hong += 1; print("HỎNG ", ten, repr(e))
    print(f"{len(bai) - hong}/{len(bai)} đạt")
    sys.exit(bool(hong))
