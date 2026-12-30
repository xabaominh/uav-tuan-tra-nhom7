package vn.nhom7.uav.repository;

import java.util.List;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.CommandLog;

@Repository
public class CommandRepository {
    private final Database db;

    public CommandRepository(Database db) {
        this.db = db;
    }

    /** Lệnh vừa gửi, UAV chưa trả lời. */
    public void insert(String id, String uav, double ts, String username, String type) {
        db.jdbc().sql("INSERT INTO commands(id, uav, ts, username, type) VALUES (?,?,?,?,?)")
                .params(id, uav, ts, username, type).update();
    }

    public void updateResult(String id, boolean ok, String reason) {
        db.jdbc().sql("UPDATE commands SET ok=?, reason=? WHERE id=?").params(ok ? 1 : 0, reason, id).update();
    }

    public List<CommandLog> findLatest(int limit) {
        return db.jdbc().sql("SELECT * FROM commands ORDER BY ts DESC LIMIT ?").param(limit).query(CommandLog.class).list();
    }
}
