package vn.nhom7.uav.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Path;
import java.time.Clock;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.TestSettings;
import vn.nhom7.uav.store.Database;

class SessionStoreTest {
    @TempDir Path dir;

    @Test void sessionLastsSevenDays() {
        try (Database db = new Database(TestSettings.in(dir))) {
            Clock now = Clock.systemUTC();
            String token = new SessionStore(db, now).create("admin");
            assertThat(new SessionStore(db, Clock.offset(now, Duration.ofDays(7).minusMinutes(1))).find(token)).isPresent();
            assertThat(new SessionStore(db, Clock.offset(now, Duration.ofDays(7).plusMinutes(1))).find(token)).isEmpty();
            assertThat(new SessionStore(db, now).find(null)).isEmpty();
        }
    }
}
