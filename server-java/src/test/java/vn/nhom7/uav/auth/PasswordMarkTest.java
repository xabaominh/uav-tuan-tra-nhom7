package vn.nhom7.uav.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Path;
import java.time.Clock;
import java.util.HexFormat;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.TestSettings;
import vn.nhom7.uav.store.Database;

class PasswordMarkTest {
    @TempDir Path dir;

    /** Số chuẩn lấy từ hashlib.scrypt của máy chủ Python, để hai bản dùng chung một tệp dữ liệu. */
    @Test void sameMarkAsThePythonServer() {
        byte[] salt = HexFormat.of().parseHex("000102030405060708090a0b0c0d0e0f");
        assertThat(HexFormat.of().formatHex(PasswordMark.mark("chi-de-thu", salt)))
                .isEqualTo("3b06e6de86c07c94c41b15393f9628606a68870f7d9bb597711be97e3c22b773"
                        + "10ae587a497844f6f8fb75094d673c48fde40a2a240ba86c3910c1ca0451c4a8");
    }

    @Test void newPasswordEndsOldSessions() {
        try (Database db = new Database(TestSettings.in(dir))) {
            SessionStore sessions = new SessionStore(db, Clock.systemUTC());
            new PasswordMark(db, TestSettings.in(dir)).endSessionsOfOldPassword();
            String token = sessions.create("admin");
            assertThat(token).hasSize(43);
            new PasswordMark(db, TestSettings.in(dir)).endSessionsOfOldPassword();
            assertThat(sessions.find(token)).as("mở lại máy chủ mà mất phiên").isPresent();
            new PasswordMark(db, TestSettings.withPassword(dir, "mat-khau-moi")).endSessionsOfOldPassword();
            assertThat(sessions.find(token)).as("mật khẩu cũ vẫn vào được").isEmpty();
        }
    }
}
