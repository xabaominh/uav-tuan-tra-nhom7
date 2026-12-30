package vn.nhom7.uav.repository;

import java.util.Optional;
import org.springframework.stereotype.Repository;

/** Lộ trình UAV đang giữ, dạng JSON như gửi cho website. Bảng có nhiều nhất một dòng. */
@Repository
public class CurrentMissionRepository {
    private final Database db;

    public CurrentMissionRepository(Database db) {
        this.db = db;
    }

    public Optional<String> find() {
        return db.jdbc().sql("SELECT data FROM current_mission").query(String.class).optional();
    }

    public void save(String data) {
        db.jdbc().sql("INSERT OR REPLACE INTO current_mission VALUES (1, ?)").param(data).update();
    }

    public void delete() {
        db.jdbc().sql("DELETE FROM current_mission").update();
    }
}
