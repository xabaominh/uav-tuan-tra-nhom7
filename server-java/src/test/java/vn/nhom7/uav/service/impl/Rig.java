package vn.nhom7.uav.service.impl;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.awaitility.Awaitility.await;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.Fakes.FakePeer;
import vn.nhom7.uav.Fakes.FakeUavLink;
import vn.nhom7.uav.Fakes.MutableClock;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.TestSettings;
import vn.nhom7.uav.entity.Session;
import vn.nhom7.uav.repository.AlertRepository;
import vn.nhom7.uav.repository.CommandRepository;
import vn.nhom7.uav.repository.CurrentMissionRepository;
import vn.nhom7.uav.repository.Database;
import vn.nhom7.uav.repository.FlightRepository;
import vn.nhom7.uav.repository.MissionRepository;
import vn.nhom7.uav.repository.TelemetryRepository;
import vn.nhom7.uav.ws.Broadcaster;

/** Phần xử lý của máy chủ với cơ sở dữ liệu thật, còn UAV, trang web và đồng hồ là giả. */
public class Rig implements AutoCloseable {
    static final Session ADMIN = new Session("a", "admin", 0);

    final Settings settings;
    public final MutableClock clock = new MutableClock();
    final FakeUavLink link = new FakeUavLink();
    final FakePeer page = new FakePeer();
    final Database db;
    public final Broadcaster broadcaster;
    public final UavStateServiceImpl live;
    final MissionServiceImpl missions;
    final CommandServiceImpl commands;
    final FlightServiceImpl flights;
    public final AlertServiceImpl alerts;
    final UavMessageServiceImpl handler;

    public Rig(Path dir) {
        settings = TestSettings.in(dir);
        db = new Database(settings);
        broadcaster = new Broadcaster(settings, Fakes.JSON);
        broadcaster.add(page, List.of());
        live = new UavStateServiceImpl(settings, clock);
        MissionRepository missionRepository = new MissionRepository(db, Fakes.JSON);
        missions = new MissionServiceImpl(missionRepository, clock);
        commands = new CommandServiceImpl(settings, live, link, new CommandRepository(db), missionRepository,
                new CurrentMissionRepository(db), broadcaster, Fakes.JSON, clock);
        flights = new FlightServiceImpl(settings, live, new FlightRepository(db), new TelemetryRepository(db), clock);
        alerts = new AlertServiceImpl(settings, live, commands, new AlertRepository(db), broadcaster, clock);
        handler = new UavMessageServiceImpl(live, commands, flights, alerts, broadcaster, Fakes.JSON, clock);
    }

    void receive(String tail, String json) {
        handler.handle("uav/thu/" + tail, json.getBytes(StandardCharsets.UTF_8));
    }

    /** Telemetry của UAV đang đậu, trừ các trường ghi trong more. */
    public void telemetry(Map<String, Object> more) {
        ObjectNode d = Fakes.JSON.createObjectNode().put("state", "IDLE").put("lat", 21.0639).put("lon", 105.7879)
                .put("alt", 0).put("battery", 100).put("distance", 400).put("wp", 0);
        more.forEach((k, v) -> d.set(k, Fakes.JSON.valueToTree(v)));
        receive("telemetry", d.toString());
    }

    void telemetry() {
        telemetry(Map.of());
    }

    public List<JsonNode> pageHears(String type, int count) {
        await().atMost(2, SECONDS).until(() -> page.texts(type).size() >= count);
        return page.texts(type);
    }

    /** Chạy việc trong lúc một chương trình khác đang ghi dở vào cùng tệp cơ sở dữ liệu. Trả về thời gian mất. */
    Duration whileDatabaseBusy(Runnable work) throws Exception {
        try (var other = DriverManager.getConnection("jdbc:sqlite:" + settings.dbPath()); var s = other.createStatement()) {
            s.execute("BEGIN IMMEDIATE");
            long start = System.nanoTime();
            try {
                work.run();
                return Duration.ofNanos(System.nanoTime() - start);
            } finally {
                s.execute("ROLLBACK");
            }
        }
    }

    @Override
    public void close() {
        db.close();
    }
}
