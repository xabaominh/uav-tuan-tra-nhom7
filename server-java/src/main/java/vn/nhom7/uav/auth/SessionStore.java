package vn.nhom7.uav.auth;

import java.security.SecureRandom;
import java.time.Clock;
import java.util.Base64;
import java.util.Optional;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.store.Database;

@Component
public class SessionStore {
    private static final int SECONDS = 7 * 86400;

    private final SecureRandom random = new SecureRandom();
    private final Database db;
    private final Clock clock;

    public SessionStore(Database db, Clock clock) {
        this.db = db;
        this.clock = clock;
    }

    public String create(String username) {
        byte[] bytes = new byte[32];
        random.nextBytes(bytes);
        String token = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
        double now = Times.now(clock);
        db.jdbc().sql("DELETE FROM sessions WHERE expires<?").param(now).update();
        db.jdbc().sql("INSERT INTO sessions VALUES (?,?,?)").params(token, username, now + SECONDS).update();
        return token;
    }

    public Optional<Session> find(String token) {
        return db.jdbc().sql("SELECT token, username, expires FROM sessions WHERE token=? AND expires>?")
                .params(token == null ? "" : token, Times.now(clock)).query(Session.class).optional();
    }

    public void delete(String token) {
        db.jdbc().sql("DELETE FROM sessions WHERE token=?").param(token).update();
    }
}
