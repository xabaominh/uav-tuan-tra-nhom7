package vn.nhom7.uav.repository;

import java.util.Optional;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.PasswordMark;

/** Bảng có nhiều nhất một dòng. */
@Repository
public class PasswordMarkRepository {
    private final Database db;

    public PasswordMarkRepository(Database db) {
        this.db = db;
    }

    public Optional<PasswordMark> find() {
        return db.jdbc().sql("SELECT salt, mark FROM password_mark")
                .query((r, i) -> new PasswordMark(r.getBytes("salt"), r.getBytes("mark"))).optional();
    }

    public void save(PasswordMark p) {
        db.jdbc().sql("INSERT OR REPLACE INTO password_mark VALUES (1, ?, ?)").params(p.salt(), p.mark()).update();
    }
}
