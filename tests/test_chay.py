"""Kiểm thử phần cài thư viện và phần chạy máy chủ Java của chay.py. Không cài gì thật, không cần mạng. Chạy: python tests/test_chay.py"""
import os
import shutil
import struct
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
        chay.subprocess = SimpleNamespace(run=self.chay_lenh)
        self.python((3, 13))
        self.java, self.jdk, self.mvnw = Path(thu_muc) / "server-java", [], []
        chay.JAVA, chay.JAR = self.java, self.java / "target" / "uav-server.jar"
        chay.cac_jdk = lambda: self.jdk

    def python(self, ban):
        chay.sys = SimpleNamespace(version_info=ban)

    def tao_moi_truong(self, thu_muc, with_pip, clear):
        shutil.rmtree(thu_muc, ignore_errors=True)
        thu_muc.mkdir(); chay.PYTHON.touch()
        self.tao += 1

    def chay_lenh(self, lenh, **them):
        if any("mvnw" in str(x) for x in lenh):
            self.mvnw.append(them["env"]["JAVA_HOME"])
            return SimpleNamespace(returncode=self.dung_jar_xong())
        ten = Path(lenh[-1])
        ten = "camera" if "camera" in ten.name else ten.parent.name
        self.cai.append(ten)
        return SimpleNamespace(returncode=int(ten in self.hong))

    def mo(self):
        """Bấm đúp CHAY-DEMO.bat. Trả về (có tạo lại môi trường không, đã cài những gì)."""
        truoc, self.cai = self.tao, []
        chay.cai_thu_vien()
        return self.tao > truoc, self.cai


    def cai_jdk(self, ten, ban, thu_vien_c=None):
        """Một thư mục JDK giả. thu_vien_c là phiên bản của msvcp140.dll đi kèm, như (14, 36)."""
        nha = self.java.parent / ten
        (nha / "bin").mkdir(parents=True)
        (nha / "release").write_text(f'IMPLEMENTOR="Thử"\nJAVA_VERSION="{ban}"\n', encoding="utf-8")
        if thu_vien_c:
            so = struct.pack("<3I", 0xFEEF04BD, 0x10000, thu_vien_c[0] << 16 | thu_vien_c[1])
            (nha / "bin" / "msvcp140.dll").write_bytes(b"MZ" + bytes(98) + so + bytes(50))
        self.jdk.append(nha)
        return nha

    def ma_nguon(self, luc):
        """Mã nguồn của máy chủ Java, sửa lần cuối vào lúc đã cho."""
        for ten in ("pom.xml", "src/main/java/A.java"):
            self.tep(self.java / ten, luc)

    def tep(self, tep, luc):
        tep.parent.mkdir(parents=True, exist_ok=True)
        tep.write_text("x"); os.utime(tep, (luc, luc))

    def dung_jar_xong(self):
        self.tep(chay.JAR, 9000)
        return 0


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


def test_jar_built_when_missing(may):
    nha = may.cai_jdk("jdk-21", "21.0.12"); may.ma_nguon(1000)
    assert chay.can_dung_jar()
    chay.dung_jar(nha)
    assert may.mvnw == [str(nha)] and not chay.can_dung_jar()

def test_jar_reused(may):
    may.ma_nguon(1000); may.tep(chay.JAR, 2000)
    chay.dung_jar(may.cai_jdk("jdk-21", "21.0.12"))
    assert may.mvnw == []

def test_jar_rebuilt_after_source_change(may):
    for ten in ("pom.xml", "src/main/java/A.java"):
        may.mvnw = []
        may.ma_nguon(1000); may.tep(chay.JAR, 2000); may.tep(may.java / ten, 3000)
        chay.dung_jar(may.jdk[0] if may.jdk else may.cai_jdk("jdk-21", "21.0.12"))
        assert len(may.mvnw) == 1, ten

def test_folder_name_with_accents(may):
    """java.exe trên Windows làm hỏng chữ có dấu trong tham số, nên tên thư mục dự án không được nằm trong đó."""
    chay.SERVER, chay.JAR = Path("Đồ án UAV/server").absolute(), Path("Đồ án UAV/server-java/target/uav-server.jar").absolute()
    try:
        _, *tham_so = map(str, chay.lenh_java(may.cai_jdk("jdk-21", "21.0.12")))
        jar = tham_so[tham_so.index("-jar") + 1]
        assert " ".join(tham_so).isascii(), tham_so
        assert (chay.SERVER / jar).resolve() == chay.JAR, jar         # máy chủ được mở từ thư mục server/
    finally:
        chay.SERVER = chay.GOC / "server"

def test_failed_build_stops(may):
    may.ma_nguon(1000); may.dung_jar_xong = lambda: 1
    assert "không dựng được" in loi_khi(lambda: chay.dung_jar(may.cai_jdk("jdk-21", "21.0.12")))

def test_old_java_is_explained(may):
    may.cai_jdk("jre", "1.8.0_451"); may.cai_jdk("jdk-17", "17.0.9")
    assert "cần Java 21 trở lên" in loi_khi(chay.tim_jdk)

def test_no_java_is_explained(may):
    assert "cần Java 21 trở lên" in loi_khi(chay.tim_jdk)

def test_java_that_would_lose_person_detection_is_avoided(may):
    """Như máy đã gặp: JDK 23 đứng đầu nhưng kèm thư viện C++ cũ, JDK 21 dùng được nằm ở thư mục khác."""
    may.cai_jdk("jdk-23", "23.0.2", (14, 36)); dung_duoc = may.cai_jdk("ms-21", "21.0.12.1", (14, 44))
    assert chay.tim_jdk() == dung_duoc

def test_java_21_comes_first(may):
    may.cai_jdk("jdk-25", "25", (14, 44)); nha = may.cai_jdk("jdk-21", "21.0.12", (14, 40))
    assert chay.tim_jdk() == nha

def test_newer_java_is_used_when_there_is_no_21(may):
    may.cai_jdk("jdk-17", "17.0.9"); nha = may.cai_jdk("jdk-25", "25.0.1")
    assert chay.tim_jdk() == nha

def test_java_with_old_library_is_better_than_none(may):
    """Mất nhận diện người nhưng vẫn bay được. Máy chủ tự ghi lý do."""
    nha = may.cai_jdk("jdk-23", "23.0.2", (14, 36))
    assert chay.tim_jdk() == nha


def loi_khi(viec):
    """Dòng báo lỗi mà người dùng thấy khi viec() dừng chương trình."""
    try:
        viec()
    except SystemExit as e:
        return str(e)
    raise AssertionError("không dừng lại")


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
