package vn.nhom7.uav.repository;

import java.util.List;
import java.util.Optional;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.Telemetry;

@Repository
public class TelemetryRepository {
    private final Database db;

    public TelemetryRepository(Database db) {
        this.db = db;
    }

    public void insert(Telemetry t) {
        db.jdbc().sql("INSERT INTO telemetry VALUES (?,?,?,?,?,?,?,?,?)")
                .params(t.flightId(), t.ts(), t.lat(), t.lon(), t.alt(), t.speed(), t.battery(), t.distance(), t.state()).update();
    }

    /** Giờ của mẫu cuối cùng trong chuyến bay. */
    public Optional<Double> findLastTs(long flightId) {
        return db.jdbc().sql("SELECT MAX(ts) FROM telemetry WHERE flight_id=?").param(flightId).query(Double.class).optional();
    }

    public List<Telemetry> findByFlightId(long flightId) {
        return db.jdbc().sql("SELECT * FROM telemetry WHERE flight_id=? ORDER BY ts").param(flightId).query(Telemetry.class).list();
    }
}
