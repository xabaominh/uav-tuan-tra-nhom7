package vn.nhom7.uav.api;

import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.store.Database;

@RestController
class HistoryController {
    private static final int MAX = 500;

    private final Database db;

    HistoryController(Database db) {
        this.db = db;
    }

    @GetMapping("/api/commands")
    List<Map<String, Object>> commands(@RequestParam(defaultValue = "50") int limit) {
        return db.jdbc().sql("SELECT * FROM commands ORDER BY ts DESC LIMIT ?").param(Math.clamp(limit, 0, MAX)).query().listOfRows();
    }
}
