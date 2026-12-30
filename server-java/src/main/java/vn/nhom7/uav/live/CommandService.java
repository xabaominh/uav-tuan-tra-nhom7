package vn.nhom7.uav.live;

import java.security.SecureRandom;
import java.time.Clock;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.api.ApiException;
import vn.nhom7.uav.auth.Session;
import vn.nhom7.uav.mqtt.UavLink;
import vn.nhom7.uav.store.Database;
import vn.nhom7.uav.store.MissionStore;
import vn.nhom7.uav.ws.Broadcaster;

/** Mọi thứ gửi xuống UAV: lệnh bay, lộ trình, tình huống giả lập và nhịp máy chủ. */
@Component
public class CommandService implements Beat {
    private static final Set<String> COMMANDS = Set.of("TAKEOFF", "START_PATROL", "RTL", "LAND", "ESTOP", "RESET", "MANUAL");
    private static final int MANUAL_LOCK = 5;       // giây giữ quyền lái sau lệnh lái tay cuối cùng
    private static final int OVERRIDE_LOCK = 3;     // giây chặn lái tay sau khi phiên khác ra lệnh

    private record Assigned(long id, String name, List<MissionStore.Point> points) {}

    private record Ack(String cmd_id, boolean ok, String reason) {}

    private final SecureRandom random = new SecureRandom();
    private final Settings settings;
    private final LiveState live;
    private final UavLink link;
    private final Database db;
    private final MissionStore missions;
    private final Broadcaster broadcaster;
    private final JsonMapper json;
    private final Clock clock;

    // Các trường dưới đây được giữ bằng khóa của LiveState
    private final Map<String, JsonNode> assigning = new HashMap<>();    // mã lệnh -> lộ trình đang chờ UAV trả lời
    private String pilot;               // token đang giữ quyền lái
    private double pilotUntil;
    private String commander;           // token vừa ra lệnh không phải lái tay
    private double commanderUntil;

    public CommandService(Settings settings, LiveState live, UavLink link, Database db, MissionStore missions,
                          Broadcaster broadcaster, JsonMapper json, Clock clock) {
        this.settings = settings;
        this.live = live;
        this.link = link;
        this.db = db;
        this.missions = missions;
        this.broadcaster = broadcaster;
        this.json = json;
        this.clock = clock;
    }

    /** Trả về mã lệnh. Kết quả thật đến sau qua bản tin ack. */
    public String command(String type, Map<String, Double> params, Session session) {
        if (!COMMANDS.contains(type)) {
            throw new ApiException(422, "Lệnh không hợp lệ");
        }
        // NaN lọt xuống UAV thì thành tiến hết cỡ. Kiểm ở đây vì Jackson đổi cả chuỗi "NaN" thành số
        if (params.values().stream().anyMatch(v -> v == null || !Double.isFinite(v))) {
            throw new ApiException(422, "Dữ liệu gửi lên không hợp lệ");
        }
        boolean manual = type.equals("MANUAL");
        return live.locked(() -> {
            double now = Times.now(clock);
            if (manual) {
                // Phím lái đang giữ ở máy khác không được ghi đè lệnh như Quay về, Hạ cánh
                if (heldByOther(commander, commanderUntil, session, now)) {
                    throw new ApiException(423, "Người khác vừa ra lệnh cho UAV");
                }
                if (heldByOther(pilot, pilotUntil, session, now)) {
                    throw new ApiException(423, "Người khác đang lái UAV");
                }
                pilot = session.token();
                pilotUntil = now + MANUAL_LOCK;
            }
            String cmdId = send("command", type, Map.of("type", type, "params", params), session);
            if (!manual) {
                pilot = null;
                commander = session.token();
                commanderUntil = now + OVERRIDE_LOCK;
            }
            return cmdId;
        });
    }

    private static boolean heldByOther(String holder, double until, Session session, double now) {
        return holder != null && !holder.equals(session.token()) && now < until;
    }

    public String assignMission(long missionId, Session session) {
        MissionStore.Mission m = missions.find(missionId).orElseThrow(() -> new ApiException(404, "Không có lộ trình này"));
        return live.locked(() -> {
            String cmdId = send("mission", "MISSION", Map.of("alt", m.alt(), "points", m.points()), session);
            assigning.put(cmdId, json.valueToTree(new Assigned(m.id(), m.name(), m.points())));
            return cmdId;
        });
    }

    /** Tạo tình huống quanh UAV ảo để demo. UAV trên Wokwi thì chỉnh cảm biến ngay trên mạch. */
    public void simulate(String action) {
        if (!settings.sim()) {
            throw new ApiException(409, "Chỉ dùng được khi chạy với UAV ảo");
        }
        checkConnected();
        link.publish("sim", Map.of("action", action), 1);
    }

    private void checkConnected() {
        if (!live.online() || !link.connected()) {
            throw new ApiException(409, "UAV đang mất kết nối");
        }
    }

    private String send(String tail, String type, Map<String, ?> content, Session session) {
        checkConnected();
        byte[] id = new byte[4];
        random.nextBytes(id);
        String cmdId = HexFormat.of().formatHex(id);
        boolean manual = type.equals("MANUAL");
        double now = Times.now(clock);
        // Lệnh lái tay gửi 5 lần mỗi giây nên không ghi vào nhật ký
        if (!manual) {
            db.bestEffort("nhật ký lệnh", () -> db.jdbc()
                    .sql("INSERT INTO commands(id, uav, ts, username, type) VALUES (?,?,?,?,?)")
                    .params(cmdId, settings.uavId(), now, session.username(), type).update());
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("cmd_id", cmdId);
        body.putAll(content);
        // Mạng nghẽn có thể giữ lệnh lại rồi mới chuyển đi. UAV không biết giờ thật, nên ghi giờ gửi theo đồng hồ
        // của chính nó để nó bỏ lệnh tới quá muộn
        if (live.uavMs != null) {
            body.put("at", live.uavMs + Math.round((Times.now(clock) - live.lastSeen) * 1000));
        }
        link.publish(tail, body, manual ? 0 : 1);
        return cmdId;
    }

    /** UAV trả lời một lệnh. Nhận lộ trình thì từ đây các trang mới vẽ lộ trình đó. */
    void onAck(JsonNode d) {
        String cmdId = d.required("cmd_id").asString();
        boolean ok = d.required("ok").asBoolean();
        String reason = d.path("reason").isString() ? d.path("reason").stringValue() : null;
        db.bestEffort("kết quả lệnh", () -> db.jdbc().sql("UPDATE commands SET ok=?, reason=? WHERE id=?")
                .params(ok ? 1 : 0, reason, cmdId).update());
        JsonNode mission = assigning.remove(cmdId);
        if (mission != null && ok) {
            live.mission = mission;
            db.bestEffort("lộ trình đang giao", () -> db.jdbc()
                    .sql("INSERT OR REPLACE INTO current_mission VALUES (1, ?)").param(mission.toString()).update());
            broadcaster.broadcast("mission", mission);
        }
        broadcaster.broadcast("ack", new Ack(cmdId, ok, reason));
    }

    /** UAV vừa khởi động lại thì không còn lộ trình. Bản tin không có wpCount thì chưa đủ căn cứ để bỏ. */
    void forgetLostMission(JsonNode telemetry) {
        JsonNode count = telemetry.path("wpCount");
        if (live.mission != null && count.isNumber() && count.doubleValue() == 0) {
            live.mission = null;
            db.bestEffort("lộ trình đang giao", () -> db.jdbc().sql("DELETE FROM current_mission").update());
        }
    }

    /** Lộ trình UAV đang giữ từ trước khi máy chủ mở lại. */
    public void loadMission() {
        live.locked(() -> {
            live.mission = db.jdbc().sql("SELECT data FROM current_mission").query(String.class).optional()
                    .map(json::readTree).orElse(null);
        });
    }

    /** Báo cho UAV biết máy chủ còn sống, kèm id các cảnh báo đã nhận để nó thôi gửi lại. */
    void sendHeartbeat() {
        if (link.connected()) {
            link.publish("heartbeat", live.locked(() -> live.events.stream().map(e -> e.get("id")).toList()), 0);
        }
    }

    @Override
    public void beat() {
        sendHeartbeat();
    }
}
