package vn.nhom7.uav.auth;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import org.bouncycastle.crypto.generators.SCrypt;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.store.Database;

/** Đổi ADMIN_PASS rồi mở lại máy chủ thì phiên đăng nhập bằng mật khẩu cũ phải hết hiệu lực. */
@Component
public class PasswordMark {
    private record Saved(byte[] salt, byte[] mark) {}

    private final Database db;
    private final Settings settings;

    public PasswordMark(Database db, Settings settings) {
        this.db = db;
        this.settings = settings;
    }

    static byte[] mark(String password, byte[] salt) {
        return SCrypt.generate(password.getBytes(StandardCharsets.UTF_8), salt, 1 << 14, 8, 1, 64);
    }

    public void endSessionsOfOldPassword() {
        Saved saved = db.jdbc().sql("SELECT salt, mark FROM password_mark")
                .query((row, i) -> new Saved(row.getBytes("salt"), row.getBytes("mark"))).optional().orElse(null);
        byte[] salt = saved != null ? saved.salt() : SecureRandom.getSeed(16);
        byte[] mark = mark(settings.adminPass(), salt);
        if (saved == null || !Arrays.equals(saved.mark(), mark)) {
            db.jdbc().sql("DELETE FROM sessions").update();
            db.jdbc().sql("INSERT OR REPLACE INTO password_mark VALUES (1, ?, ?)").params(salt, mark).update();
        }
    }
}
