package vn.nhom7.uav.repository;

import java.util.Optional;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.Session;

@Repository
public class SessionRepository {
    private final Database db;

    public SessionRepository(Database db) {
        this.db = db;
    }

    /** Phiên còn hạn tại thời điểm now. */
    public Optional<Session> findValid(String token, double now) {
        return db.jdbc().sql("SELECT token, username, expires FROM sessions WHERE token=? AND expires>?")
                .params(token, now).query(Session.class).optional();
    }

    public void insert(Session s) {
        db.jdbc().sql("INSERT INTO sessions VALUES (?,?,?)").params(s.token(), s.username(), s.expires()).update();
    }

    public void deleteByToken(String token) {
        db.jdbc().sql("DELETE FROM sessions WHERE token=?").param(token).update();
    }

    public void deleteExpired(double now) {
        db.jdbc().sql("DELETE FROM sessions WHERE expires<?").param(now).update();
    }

    public void deleteAll() {
        db.jdbc().sql("DELETE FROM sessions").update();
    }
}
