package vn.nhom7.uav.service.impl;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Clock;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.TreeMap;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.entity.Alert;
import vn.nhom7.uav.repository.AlertRepository;
import vn.nhom7.uav.repository.BestEffort;
import vn.nhom7.uav.schedule.Beat;
import vn.nhom7.uav.service.AlertService;
import vn.nhom7.uav.service.CommandService;
import vn.nhom7.uav.ws.Broadcaster;

@Service
public class AlertServiceImpl implements AlertService, Beat {
    private static final Logger log = LoggerFactory.getLogger(AlertService.class);
    private static final int MERGE = 30;            // giây: PIR và camera cùng thấy người thì chỉ là một cảnh báo
    private static final int REMEMBER = 16;         // số cảnh báo gần nhất báo lại cho UAV là đã nhận
    private static final int MAX = 500;

    private final SecureRandom random = new SecureRandom();
    private final Settings settings;
    private final UavStateServiceImpl live;
    private final CommandService commands;
    private final AlertRepository alerts;
    private final Broadcaster broadcaster;
    private final Clock clock;

    // Các trường dưới đây được giữ bằng khóa của UavStateService
    private final TreeMap<Long, Alert> unsaved = new TreeMap<>();   // chưa ghi được vì cơ sở dữ liệu bận
    private Long intruder;                                          // cảnh báo có người gần nhất
    private double intruderSeen;

    public AlertServiceImpl(Settings settings, UavStateServiceImpl live, CommandService commands, AlertRepository alerts,
                            Broadcaster broadcaster, Clock clock) {
        this.settings = settings;
        this.live = live;
        this.commands = commands;
        this.alerts = alerts;
        this.broadcaster = broadcaster;
        this.clock = clock;
    }

    private Optional<Alert> find(long id) {
        return unsaved.containsKey(id) ? Optional.of(unsaved.get(id)) : alerts.findById(id);
    }

    /** Giữ trong bộ nhớ tới khi ghi được, vì UAV thôi gửi lại sau khi nghe báo đã nhận. */
    private Alert store(Alert alert) {
        unsaved.put(alert.id(), alert);
        flush();
        return alert;
    }

    private void flush() {
        BestEffort.write("cảnh báo, sẽ ghi lại sau", () -> {
            for (Alert a : List.copyOf(unsaved.values())) {
                alerts.save(a);
                unsaved.remove(a.id());
            }
        });
    }

    private Alert create(String kind, String level, double lat, double lon, String message, String source, String picture) {
        long id = Math.max(alerts.findMaxId(), unsaved.isEmpty() ? 0 : unsaved.lastKey()) + 1;
        return store(new Alert(id, settings.uavId(), Times.now(clock), kind, level, lat, lon, message, false, source, picture));
    }

    /** Cảnh báo có người còn mới, để lần thấy tiếp theo gộp vào đó. */
    private Optional<Alert> recentIntruder() {
        return intruder == null || Times.now(clock) - intruderSeen > MERGE ? Optional.empty() : find(intruder);
    }

    /** PIR và camera thấy cùng một người thì gộp vào một cảnh báo, giữ ảnh đầu tiên. Trống là không có gì mới để báo. */
    private Optional<Alert> reportIntruder(String source, String level, double lat, double lon, String message, String picture) {
        Alert old = recentIntruder().orElse(null);
        intruderSeen = Times.now(clock);
        if (old == null) {
            Alert alert = create("INTRUDER", level, lat, lon, message, source, picture);
            intruder = alert.id();
            return Optional.of(alert);
        }
        String both = old.source().contains(source) ? old.source() : "pir+camera";
        if (both.equals(old.source()) && (picture == null || old.hasPicture())) {
            return Optional.empty();
        }
        return Optional.of(store(old.seenBy(both, old.hasPicture() ? old.picture() : picture)));
    }

    @Override
    public void onEvent(JsonNode d) {
        String kind = d.required("kind").asString(), level = d.required("level").asString(), message = d.required("message").asString();
        double lat = UavMessageServiceImpl.number(d, "lat"), lon = UavMessageServiceImpl.number(d, "lon");
        boolean named = d.has("id");
        Optional<Alert> news = Optional.empty();
        if (!named || !live.events.contains(d)) {           // có rồi là UAV gửi lại vì chưa nghe báo nhận
            news = kind.equals("INTRUDER") ? reportIntruder("pir", level, lat, lon, message, null)
                    : Optional.of(create(kind, level, lat, lon, message, null, null));
            if (named) {
                live.events.add(d);
                if (live.events.size() > REMEMBER) {
                    live.events.remove();
                }
            }
        }
        if (named) {
            commands.sendHeartbeat();
        }
        news.ifPresent(a -> broadcaster.broadcast("alert", a));
    }

    @Override
    public void onCameraPerson(byte[] jpeg) {
        live.locked(() -> {
            JsonNode s = live.state;
            if (!live.online() || Set.of("IDLE", "EMERGENCY").contains(s.path("state").asString(""))) {
                return;
            }
            String picture = recentIntruder().filter(Alert::hasPicture).isPresent() ? null : save(jpeg);
            reportIntruder("camera", "critical", s.get("lat").doubleValue(), s.get("lon").doubleValue(),
                    "Camera phát hiện người trong khu vực tuần tra", picture)
                    .ifPresent(a -> broadcaster.broadcast("alert", a));
        });
    }

    /** Trả về tên tệp. Không lưu được ảnh thì vẫn phải báo có người, nên chỉ trả về null. */
    private String save(byte[] jpeg) {
        byte[] id = new byte[4];
        random.nextBytes(id);
        String name = clock.instant().getEpochSecond() + "-" + HexFormat.of().formatHex(id) + ".jpg";
        try {
            Files.write(settings.snapDir().resolve(name), jpeg);
            return name;
        } catch (IOException e) {
            log.warn("Không lưu được ảnh cảnh báo: {}", e.toString());
            return null;
        }
    }

    @Override
    public List<Alert> list(int limit) {
        int max = Math.clamp(limit, 0, MAX);
        return live.locked(() -> {
            TreeMap<Long, Alert> all = new TreeMap<>();
            alerts.findLatest(max).forEach(a -> all.put(a.id(), a));
            all.putAll(unsaved);
            return all.descendingMap().values().stream().limit(max).toList();
        });
    }

    @Override
    public void ack(long id) {
        live.locked(() -> find(id).ifPresent(a -> {
            store(a.handled());
            broadcaster.broadcast("alert_acked", Map.of("id", id));
        }));
    }

    @Override
    public Optional<Path> picture(long id) {
        return live.locked(() -> find(id)).filter(Alert::hasPicture)
                .map(a -> settings.snapDir().resolve(a.picture())).filter(Files::exists);
    }

    @Override
    public void beat() {
        live.locked(this::flush);
    }
}
