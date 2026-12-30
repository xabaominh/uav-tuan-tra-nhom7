package vn.nhom7.uav;

import java.nio.file.Path;

/** Cấu hình dùng chung cho các bài thử: UAV tên "thu", dữ liệu nằm trong thư mục tạm. */
public final class TestSettings {
    private TestSettings() {}

    public static Settings in(Path dir) {
        return withPassword(dir, "chi-de-thu");
    }

    public static Settings withPassword(Path dir, String password) {
        return new Settings("admin", password, "thu", "UAV thử", dir.resolve("uav.db"), dir.resolve("anh-canh-bao"),
                true, 10, "127.0.0.1", 1, false, "", "", dir.resolve("khong-co.onnx"), dir.resolve("web"));
    }
}
