package vn.nhom7.uav.service.impl;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Path;
import java.time.Clock;
import java.time.Duration;
import java.util.HexFormat;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.TestSettings;
import vn.nhom7.uav.repository.Database;
import vn.nhom7.uav.repository.PasswordMarkRepository;
import vn.nhom7.uav.repository.SessionRepository;

class AuthServiceImplTest {
    private static final String PASSWORD = "chi-de-thu";

    @TempDir Path dir;

    /** Máy chủ mở với mật khẩu và đồng hồ này, trên cùng một cơ sở dữ liệu. */
    AuthServiceImpl auth(Database db, String password, Clock clock) {
        return new AuthServiceImpl(TestSettings.withPassword(dir, password), new SessionRepository(db),
                new PasswordMarkRepository(db), clock);
    }

    /** Số chuẩn lấy từ hashlib.scrypt của máy chủ Python, để hai bản dùng chung một tệp dữ liệu. */
    @Test void sameMarkAsThePythonServer() {
        byte[] salt = HexFormat.of().parseHex("000102030405060708090a0b0c0d0e0f");
        assertThat(HexFormat.of().formatHex(AuthServiceImpl.mark(PASSWORD, salt)))
                .isEqualTo("3b06e6de86c07c94c41b15393f9628606a68870f7d9bb597711be97e3c22b773"
                        + "10ae587a497844f6f8fb75094d673c48fde40a2a240ba86c3910c1ca0451c4a8");
    }

    @Test void newPasswordEndsOldSessions() {
        Clock now = Clock.systemUTC();
        try (Database db = new Database(TestSettings.in(dir))) {
            AuthServiceImpl auth = auth(db, PASSWORD, now);
            auth.endSessionsOfOldPassword();
            String token = auth.login("admin", PASSWORD);
            assertThat(token).hasSize(43);
            auth(db, PASSWORD, now).endSessionsOfOldPassword();
            assertThat(auth.find(token)).as("mở lại máy chủ mà mất phiên").isPresent();
            auth(db, "mat-khau-moi", now).endSessionsOfOldPassword();
            assertThat(auth.find(token)).as("mật khẩu cũ vẫn vào được").isEmpty();
        }
    }

    @Test void sessionLastsSevenDays() {
        Clock now = Clock.systemUTC();
        try (Database db = new Database(TestSettings.in(dir))) {
            AuthServiceImpl auth = auth(db, PASSWORD, now);
            String token = auth.login("admin", PASSWORD);
            assertThat(auth(db, PASSWORD, Clock.offset(now, Duration.ofDays(7).minusMinutes(1))).find(token)).isPresent();
            assertThat(auth(db, PASSWORD, Clock.offset(now, Duration.ofDays(7).plusMinutes(1))).find(token)).isEmpty();
            assertThat(auth.find(null)).isEmpty();
        }
    }
}
