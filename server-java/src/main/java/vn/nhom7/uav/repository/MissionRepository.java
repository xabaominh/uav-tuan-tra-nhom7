package vn.nhom7.uav.repository;

import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Repository;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.entity.Mission;
import vn.nhom7.uav.entity.Point;

@Repository
public class MissionRepository {
    private final Database db;
    private final JsonMapper json;
    private final RowMapper<Mission> row;

    public MissionRepository(Database db, JsonMapper json) {
        this.db = db;
        this.json = json;
        row = (r, i) -> new Mission(r.getLong("id"), r.getString("name"), r.getDouble("alt"),
                json.readValue(r.getString("points"), new TypeReference<List<Point>>() {}), r.getDouble("created"));
    }

    public List<Mission> findAll() {
        return db.jdbc().sql("SELECT * FROM missions ORDER BY id DESC").query(row).list();
    }

    public Optional<Mission> findById(long id) {
        return db.jdbc().sql("SELECT * FROM missions WHERE id=?").param(id).query(row).optional();
    }

    /** Trả về số thứ tự vừa cấp. */
    public long insert(String name, double alt, List<Point> points, double created) {
        GeneratedKeyHolder id = new GeneratedKeyHolder();
        db.jdbc().sql("INSERT INTO missions(name, alt, points, created) VALUES (?,?,?,?)")
                .params(name, alt, json.writeValueAsString(points), created).update(id);
        return id.getKey().longValue();
    }

    public void deleteById(long id) {
        db.jdbc().sql("DELETE FROM missions WHERE id=?").param(id).update();
    }
}
