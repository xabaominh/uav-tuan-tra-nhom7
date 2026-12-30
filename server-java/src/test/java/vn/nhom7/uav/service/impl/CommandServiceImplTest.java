package vn.nhom7.uav.service.impl;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.Fakes.Sent;
import vn.nhom7.uav.entity.Point;
import vn.nhom7.uav.entity.Session;
import vn.nhom7.uav.exception.ApiException;

class CommandServiceImplTest {
    @TempDir Path dir;
    Rig rig;

    @BeforeEach void open() {
        rig = new Rig(dir);
    }

    @AfterEach void close() {
        rig.close();
    }

    String command(String type) {
        return rig.commands.command(type, Map.of(), Rig.ADMIN);
    }

    /** Giao lộ trình rồi UAV trả lời đã nhận. Trả về lộ trình đúng như các trang phải thấy. */
    JsonNode assign() {
        rig.telemetry();
        long id = rig.missions.create("Cổng bắc", 10, List.of(new Point(21.0644, 105.7879)));
        String cmdId = rig.commands.assignMission(id, Rig.ADMIN);
        rig.receive("ack", "{\"cmd_id\":\"" + cmdId + "\",\"ok\":true}");
        return Fakes.JSON.readTree("{\"id\":" + id + ",\"name\":\"Cổng bắc\",\"points\":[{\"lat\":21.0644,\"lon\":105.7879}]}");
    }

    /** Đọc lại từ chữ, vì với Jackson số 1 kiểu int và kiểu long là hai giá trị khác nhau. */
    JsonNode shownRoute() {
        return Fakes.JSON.readTree(rig.live.view().toString()).get("mission");
    }

    List<JsonNode> savedRoutes() {
        return rig.db.jdbc().sql("SELECT data FROM current_mission").query(String.class).list().stream()
                .map(Fakes.JSON::readTree).toList();
    }

    List<Map<String, Object>> commandRows() {
        return rig.db.jdbc().sql("SELECT * FROM commands").query().listOfRows();
    }

    @Test void estopSentWhileDatabaseBusy() throws Exception {
        rig.telemetry(Map.of("state", "PATROL"));
        Duration took = rig.whileDatabaseBusy(() -> command("ESTOP"));
        assertThat(rig.link.sent("command")).extracting(b -> b.get("type").asString()).containsExactly("ESTOP");
        assertThat(took).as("lệnh dừng bị giữ lại").isLessThan(Duration.ofSeconds(1));
    }

    @Test void commandIsStampedWithTheUavClock() {
        rig.telemetry(Map.of("ms", 5000));
        rig.clock.set(1003);
        command("TAKEOFF");
        assertThat(rig.link.sent("command").getLast().get("at").longValue()).isEqualTo(8000);
    }

    @Test void manualUsesQos0AndOthersQos1() {
        rig.telemetry();
        command("MANUAL");
        command("LAND");
        assertThat(rig.link.sent()).extracting(Sent::qos).containsExactly(0, 1);
    }

    @Test void manualIsNotLogged() {
        rig.telemetry();
        command("MANUAL");
        assertThat(commandRows()).isEmpty();
        command("LAND");
        assertThat(commandRows()).singleElement().satisfies(r -> assertThat(r)
                .containsEntry("type", "LAND").containsEntry("username", "admin").containsEntry("ok", null));
    }

    @Test void stickMustBeARealNumber() {
        rig.telemetry(Map.of("state", "MANUAL"));
        for (double v : new double[] {Double.NaN, Double.POSITIVE_INFINITY}) {
            assertThatThrownBy(() -> rig.commands.command("MANUAL", Map.of("forward", v), Rig.ADMIN))
                    .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.status()).isEqualTo(422));
        }
        assertThat(rig.link.sent()).isEmpty();
    }

    @Test void nothingIsSentWhenTheUavOrTheBrokerIsGone() {
        assertThatThrownBy(() -> command("TAKEOFF")).hasMessage("UAV đang mất kết nối");
        rig.telemetry();
        rig.link.connected = false;
        assertThatThrownBy(() -> command("TAKEOFF")).hasMessage("UAV đang mất kết nối");
        assertThat(rig.link.sent()).isEmpty();
        assertThat(commandRows()).isEmpty();
    }

    /** Phím lái đang giữ ở máy khác không được ghi đè lệnh như Quay về, Hạ cánh. */
    @Test void safetyCommandBeatsTheOtherPilot() {
        Session b = new Session("b", "admin", 0);
        rig.telemetry(Map.of("state", "MANUAL"));
        command("MANUAL");
        assertThatThrownBy(() -> rig.commands.command("MANUAL", Map.of(), b)).hasMessage("Người khác đang lái UAV");
        rig.commands.command("RTL", Map.of(), b);
        assertThatThrownBy(() -> command("MANUAL")).hasMessage("Người khác vừa ra lệnh cho UAV");
        rig.clock.advance(3.1);
        command("MANUAL");
        rig.clock.advance(5.1);
        rig.commands.command("MANUAL", Map.of(), b);
    }

    @Test void uavRestartDropsRoute() {
        JsonNode route = assign();
        rig.telemetry(Map.of("wpCount", 1));
        assertThat(shownRoute()).isEqualTo(route);
        assertThat(savedRoutes()).containsExactly(route);
        rig.telemetry(Map.of("wpCount", 0));
        assertThat(shownRoute().isNull()).as("vẫn hiện lộ trình cũ").isTrue();
        assertThat(savedRoutes()).as("máy chủ chạy lại sẽ hiện lộ trình cũ").isEmpty();
    }

    @Test void newRouteAfterUavRestart() {
        rig.telemetry(Map.of("wpCount", 0));
        JsonNode route = assign();
        rig.telemetry(Map.of("wpCount", 1));
        assertThat(shownRoute()).isEqualTo(route);
        assertThat(savedRoutes()).containsExactly(route);
    }

    @Test void telemetryWithoutCountKeepsRoute() {
        JsonNode route = assign();
        rig.telemetry();
        assertThat(shownRoute()).isEqualTo(route);
        assertThat(savedRoutes()).containsExactly(route);
    }

    @Test void otherPagesGetTheNewRoute() {
        JsonNode route = assign();
        assertThat(rig.pageHears("mission", 1)).containsExactly(route);
        assertThat(rig.pageHears("ack", 1).getFirst().get("ok").booleanValue()).isTrue();
    }

    @Test void refusedRouteIsNotShown() {
        rig.telemetry();
        long id = rig.missions.create("Xa quá", 10, List.of(new Point(21, 105)));
        String cmdId = rig.commands.assignMission(id, Rig.ADMIN);
        rig.receive("ack", "{\"cmd_id\":\"" + cmdId + "\",\"ok\":false,\"reason\":\"Quá xa\"}");
        assertThat(rig.pageHears("ack", 1).getFirst().get("reason").asString()).isEqualTo("Quá xa");
        assertThat(shownRoute().isNull()).isTrue();
        assertThat(commandRows()).singleElement().satisfies(r -> assertThat(r).containsEntry("ok", 0).containsEntry("reason", "Quá xa"));
    }

    @Test void routeIsStillThereAfterAServerRestart() {
        JsonNode route = assign();
        rig.close();
        rig = new Rig(dir);
        rig.commands.loadMission();
        assertThat(shownRoute()).isEqualTo(route);
    }

    @Test void heartbeatIsSentEvenWithoutAlerts() {
        rig.commands.beat();
        rig.link.connected = false;
        rig.commands.beat();
        assertThat(rig.link.sent()).singleElement().satisfies(s -> {
            assertThat(s.tail()).isEqualTo("heartbeat");
            assertThat(s.body().toString()).isEqualTo("[]");
            assertThat(s.qos()).isZero();
        });
    }
}
