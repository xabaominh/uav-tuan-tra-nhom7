package vn.nhom7.uav.api;

import java.util.List;
import java.util.Map;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.live.Alert;
import vn.nhom7.uav.live.AlertService;
import vn.nhom7.uav.store.Database;

@RestController
class HistoryController {
    private static final int MAX = 500;

    private final Database db;
    private final AlertService alerts;

    HistoryController(Database db, AlertService alerts) {
        this.db = db;
        this.alerts = alerts;
    }

    @GetMapping("/api/alerts")
    List<Alert> alerts(@RequestParam(defaultValue = "50") int limit) {
        return alerts.list(limit);
    }

    @PostMapping("/api/alerts/{id}/ack")
    Map<String, Boolean> ack(@PathVariable long id) {
        alerts.ack(id);
        return Map.of("ok", true);
    }

    @GetMapping("/api/alerts/{id}/snapshot")
    ResponseEntity<Resource> snapshot(@PathVariable long id) {
        return ResponseEntity.ok().contentType(MediaType.IMAGE_JPEG).body(new FileSystemResource(
                alerts.picture(id).orElseThrow(() -> new ApiException(404, "Cảnh báo này không có ảnh"))));
    }

    @GetMapping("/api/flights")
    List<Map<String, Object>> flights() {
        return db.jdbc().sql("""
                SELECT f.*, MAX(t.alt) AS max_alt, MIN(t.battery) AS min_battery, COUNT(t.ts) AS samples
                FROM flights f LEFT JOIN telemetry t ON t.flight_id=f.id
                GROUP BY f.id ORDER BY f.id DESC LIMIT 100""").query().listOfRows();
    }

    @GetMapping("/api/flights/{id}/track")
    List<Map<String, Object>> track(@PathVariable long id) {
        return db.jdbc().sql("""
                SELECT ts, lat, lon, alt, speed, battery, distance, state FROM telemetry
                WHERE flight_id=? ORDER BY ts""").param(id).query().listOfRows();
    }

    @GetMapping("/api/commands")
    List<Map<String, Object>> commands(@RequestParam(defaultValue = "50") int limit) {
        return db.jdbc().sql("SELECT * FROM commands ORDER BY ts DESC LIMIT ?").param(Math.clamp(limit, 0, MAX)).query().listOfRows();
    }
}
