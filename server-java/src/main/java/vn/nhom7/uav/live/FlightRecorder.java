package vn.nhom7.uav.live;

import java.time.Clock;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.store.Database;

/** Mỗi lần cất cánh tới lúc về IDLE là một chuyến bay. */
@Component
public class FlightRecorder implements Beat {
    /** Giây: máy chủ mở lại hoặc UAV có sóng lại trong khoảng này thì nối tiếp chuyến bay đang dở. */
    private static final int RESUME = 120;

    private final Settings settings;
    private final LiveState live;
    private final Database db;
    private final Clock clock;

    public FlightRecorder(Settings settings, LiveState live, Database db, Clock clock) {
        this.settings = settings;
        this.live = live;
        this.db = db;
        this.clock = clock;
    }

    /** Chuyến bay còn dở từ lần chạy trước: mới đây thì nối tiếp, cũ thì đóng lại. */
    public void resume() {
        live.locked(() -> {
            live.flightId = db.jdbc().sql("""
                    SELECT f.id FROM flights f JOIN telemetry t ON t.flight_id=f.id WHERE f.ended IS NULL
                    GROUP BY f.id HAVING MAX(t.ts)>? ORDER BY f.id DESC LIMIT 1""")
                    .param(Times.now(clock) - RESUME).query(Long.class).optional().orElse(null);
            db.jdbc().sql("""
                    UPDATE flights SET ended=COALESCE((SELECT MAX(ts) FROM telemetry WHERE flight_id=flights.id), started)
                    WHERE ended IS NULL AND id IS NOT ?""").param(live.flightId).update();
        });
    }

    void store(ObjectNode d) {
        db.bestEffort("dữ liệu bay", () -> {
            double ts = d.get("ts").doubleValue();
            String state = d.get("state").stringValue();
            closeIfLost(ts);
            if (state.equals("IDLE")) {
                if (live.flightId != null) {
                    end(ts);
                }
                return;
            }
            if (live.flightId == null) {
                if (state.equals("EMERGENCY")) {        // dừng khẩn cấp khi còn ở mặt đất, UAV chưa bay
                    return;
                }
                GeneratedKeyHolder id = new GeneratedKeyHolder();
                db.jdbc().sql("INSERT INTO flights(uav, started) VALUES (?,?)").params(settings.uavId(), ts).update(id);
                live.flightId = id.getKey().longValue();
            }
            db.jdbc().sql("INSERT INTO telemetry VALUES (?,?,?,?,?,?,?,?,?)")
                    .params(live.flightId, ts, d.get("lat").doubleValue(), d.get("lon").doubleValue(), d.get("alt").doubleValue(),
                            optional(d, "speed"), optional(d, "battery"), optional(d, "distance"), state).update();
        });
    }

    private static Double optional(ObjectNode d, String field) {
        JsonNode value = d.path(field);
        return value.isNumber() ? value.doubleValue() : null;
    }

    private void end(double ts) {
        db.jdbc().sql("UPDATE flights SET ended=? WHERE id=?").params(ts, live.flightId).update();
        live.flightId = null;
    }

    /** UAV mất liên lạc quá lâu thì chuyến bay kết thúc ở mẫu cuối, giống lúc máy chủ khởi động lại. */
    private void closeIfLost(double now) {
        if (live.flightId == null) {
            return;
        }
        Double last = db.jdbc().sql("SELECT MAX(ts) FROM telemetry WHERE flight_id=?").param(live.flightId)
                .query(Double.class).optional().orElse(null);
        if (last != null && now - last > RESUME) {
            end(last);
        }
    }

    @Override
    public void beat() {
        live.locked(() -> {
            db.bestEffort("lúc kết thúc chuyến bay", () -> closeIfLost(Times.now(clock)));
        });
    }
}
