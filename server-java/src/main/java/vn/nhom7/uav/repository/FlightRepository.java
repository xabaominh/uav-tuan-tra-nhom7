package vn.nhom7.uav.repository;

import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Repository;
import vn.nhom7.uav.entity.Flight;

@Repository
public class FlightRepository {
    private final Database db;

    public FlightRepository(Database db) {
        this.db = db;
    }

    public List<Flight> findLatest() {
        return db.jdbc().sql("""
                SELECT f.*, MAX(t.alt) AS max_alt, MIN(t.battery) AS min_battery, COUNT(t.ts) AS samples
                FROM flights f LEFT JOIN telemetry t ON t.flight_id=f.id
                GROUP BY f.id ORDER BY f.id DESC LIMIT 100""").query(Flight.class).list();
    }

    /** Chuyến bay còn dở có mẫu telemetry sau thời điểm đã cho. */
    public Optional<Long> findOpenSince(double ts) {
        return db.jdbc().sql("""
                SELECT f.id FROM flights f JOIN telemetry t ON t.flight_id=f.id WHERE f.ended IS NULL
                GROUP BY f.id HAVING MAX(t.ts)>? ORDER BY f.id DESC LIMIT 1""").param(ts).query(Long.class).optional();
    }

    /** Đóng mọi chuyến bay còn dở ở mẫu cuối của nó, trừ chuyến keepId. keepId trống thì đóng hết. */
    public void closeOpenExcept(Long keepId) {
        db.jdbc().sql("""
                UPDATE flights SET ended=COALESCE((SELECT MAX(ts) FROM telemetry WHERE flight_id=flights.id), started)
                WHERE ended IS NULL AND id IS NOT ?""").param(keepId).update();
    }

    /** Trả về số thứ tự vừa cấp. */
    public long insert(String uav, double started) {
        GeneratedKeyHolder id = new GeneratedKeyHolder();
        db.jdbc().sql("INSERT INTO flights(uav, started) VALUES (?,?)").params(uav, started).update(id);
        return id.getKey().longValue();
    }

    public void updateEnded(long id, double ended) {
        db.jdbc().sql("UPDATE flights SET ended=? WHERE id=?").params(ended, id).update();
    }
}
