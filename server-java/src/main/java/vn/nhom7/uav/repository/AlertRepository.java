package vn.nhom7.uav.repository;

import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.Alert;

@Repository
public class AlertRepository {
    private static final RowMapper<Alert> ROW = (r, i) -> new Alert(r.getLong("id"), r.getString("uav"), r.getDouble("ts"),
            r.getString("kind"), r.getString("level"), r.getDouble("lat"), r.getDouble("lon"), r.getString("message"),
            r.getBoolean("acked"), r.getString("source"), r.getString("snapshot"));

    private final Database db;

    public AlertRepository(Database db) {
        this.db = db;
    }

    public Optional<Alert> findById(long id) {
        return db.jdbc().sql("SELECT * FROM alerts WHERE id=?").param(id).query(ROW).optional();
    }

    public List<Alert> findLatest(int limit) {
        return db.jdbc().sql("SELECT * FROM alerts ORDER BY id DESC LIMIT ?").param(limit).query(ROW).list();
    }

    /** Số thứ tự lớn nhất đã dùng, 0 nếu chưa có cảnh báo nào. */
    public long findMaxId() {
        return db.jdbc().sql("SELECT COALESCE(MAX(id), 0) FROM alerts").query(Long.class).single();
    }

    /** Có rồi thì ghi đè. */
    public void save(Alert a) {
        db.jdbc().sql("""
                INSERT OR REPLACE INTO alerts(id, uav, ts, kind, level, lat, lon, message, acked, source, snapshot)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""")
                .params(a.id(), a.uav(), a.ts(), a.kind(), a.level(), a.lat(), a.lon(), a.message(),
                        a.acked() ? 1 : 0, a.source(), a.picture()).update();
    }
}
