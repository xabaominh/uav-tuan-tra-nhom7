package vn.nhom7.uav.store;

import java.time.Clock;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Component;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.Times;

@Component
public class MissionStore {
    public record Point(double lat, double lon) {}

    public record Mission(long id, String name, double alt, List<Point> points, double created) {}

    private final Database db;
    private final JsonMapper json;
    private final Clock clock;
    private final RowMapper<Mission> row;

    public MissionStore(Database db, JsonMapper json, Clock clock) {
        this.db = db;
        this.json = json;
        this.clock = clock;
        row = (r, i) -> new Mission(r.getLong("id"), r.getString("name"), r.getDouble("alt"),
                json.readValue(r.getString("points"), new TypeReference<List<Point>>() {}), r.getDouble("created"));
    }

    public List<Mission> list() {
        return db.jdbc().sql("SELECT * FROM missions ORDER BY id DESC").query(row).list();
    }

    public Optional<Mission> find(long id) {
        return db.jdbc().sql("SELECT * FROM missions WHERE id=?").param(id).query(row).optional();
    }

    public long create(String name, double alt, List<Point> points) {
        GeneratedKeyHolder id = new GeneratedKeyHolder();
        db.jdbc().sql("INSERT INTO missions(name, alt, points, created) VALUES (?,?,?,?)")
                .params(name, alt, json.writeValueAsString(points), Times.now(clock)).update(id);
        return id.getKey().longValue();
    }

    public void delete(long id) {
        db.jdbc().sql("DELETE FROM missions WHERE id=?").param(id).update();
    }
}
