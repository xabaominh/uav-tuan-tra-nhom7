package vn.nhom7.uav.service.impl;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.entity.Alert;

class AlertServiceImplTest {
    static final byte[] JPEG = {1, 2, 3};

    @TempDir Path dir;
    Rig rig;

    @BeforeEach void open() {
        rig = new Rig(dir);
    }

    @AfterEach void close() {
        rig.close();
    }

    void event(String more) {
        rig.receive("event", "{\"kind\":\"CRASH\",\"level\":\"critical\",\"lat\":21,\"lon\":105,\"message\":\"UAV bị lật\"" + more + "}");
    }

    void pirSeesAPerson() {
        rig.receive("event", "{\"kind\":\"INTRUDER\",\"level\":\"critical\",\"lat\":21,\"lon\":105,\"message\":\"Có người\"}");
    }

    List<Alert> alerts() {
        return rig.alerts.list(50);
    }

    List<Map<String, Object>> savedAlerts() {
        return rig.db.jdbc().sql("SELECT * FROM alerts ORDER BY id").query().listOfRows();
    }

    long pictures() throws IOException {
        try (var files = Files.list(rig.settings.snapDir())) {
            return files.count();
        }
    }

    @Test void alertShownAtOnceWhileDatabaseBusy() throws Exception {
        Duration took = rig.whileDatabaseBusy(() -> {
            event("");
            assertThat(rig.pageHears("alert", 1)).extracting(a -> a.get("kind").asString()).containsExactly("CRASH");
            assertThat(alerts()).as("trang mở sau không thấy cảnh báo").extracting(Alert::kind).containsExactly("CRASH");
        });
        assertThat(took).isLessThan(Duration.ofMillis(900));
        rig.alerts.beat();
        assertThat(savedAlerts()).as("không ghi lại khi cơ sở dữ liệu rảnh").extracting(r -> r.get("kind")).containsExactly("CRASH");
        assertThat(alerts()).hasSize(1);
    }

    @Test void alertWaitsUntilDatabaseIsFree() throws Exception {
        rig.whileDatabaseBusy(() -> {
            event("");
            event("");
            rig.alerts.beat();
        });
        assertThat(alerts()).extracting(Alert::id).containsExactly(2L, 1L);
        event("");
        assertThat(savedAlerts()).extracting(r -> ((Number) r.get("id")).longValue()).containsExactly(1L, 2L, 3L);
        assertThat(rig.pageHears("alert", 3)).hasSize(3);
    }

    @Test void alertCanBeHandledWhileDatabaseBusy() throws Exception {
        rig.whileDatabaseBusy(() -> {
            event("");
            rig.alerts.ack(alerts().getFirst().id());
        });
        rig.alerts.beat();
        assertThat(savedAlerts()).extracting(r -> r.get("acked")).containsExactly(1);
    }

    @Test void onePicturePerPersonWhileDatabaseBusy() throws Exception {
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        rig.whileDatabaseBusy(() -> {
            for (int i = 0; i < 5; i++) {
                rig.alerts.onCameraPerson(JPEG);
            }
        });
        assertThat(pictures()).as("mỗi khung hình để lại một ảnh thừa").isEqualTo(1);
        assertThat(alerts()).extracting(Alert::kind, Alert::hasPicture).containsExactly(tuple("INTRUDER", true));
    }

    @Test void personAlertSavedWhenPictureCannotBe() throws Exception {
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        Files.delete(rig.settings.snapDir());               // thư mục ảnh bị xóa hoặc ổ đĩa đầy
        rig.alerts.onCameraPerson(JPEG);
        assertThat(alerts()).extracting(Alert::kind, Alert::hasPicture).containsExactly(tuple("INTRUDER", false));
    }

    @Test void uavHearsWhichAlertsArrived() {
        event(",\"id\":7");
        event(",\"id\":8");
        assertThat(rig.link.sent("heartbeat").getLast().toString()).isEqualTo("[7,8]");
        rig.link.sent().clear();
        rig.commands.beat();                                // nhịp phải nhắc lại, vì tin trước có thể đã mất
        assertThat(rig.link.sent("heartbeat")).extracting(Object::toString).containsExactly("[7,8]");
    }

    /** UAV chỉ nhớ 16 cảnh báo gần nhất nên máy chủ cũng vậy. */
    @Test void heartbeatNamesTheLast16Alerts() {
        for (int i = 1; i <= 20; i++) {
            event(",\"id\":" + i);
        }
        assertThat(rig.link.sent("heartbeat").getLast()).hasSize(16);
        assertThat(rig.link.sent("heartbeat").getLast().get(0).intValue()).isEqualTo(5);
    }

    @Test void alertSentAgainIsNotDoubled() {
        event(",\"id\":7");
        event(",\"id\":7");
        assertThat(alerts()).hasSize(1);
        event("");
        event("");                                          // UAV ảo không gửi id: hai lần là hai cảnh báo
        assertThat(alerts()).hasSize(3);
        assertThat(rig.pageHears("alert", 3)).hasSize(3);
    }

    @Test void otherPagesHearThatAnAlertWasHandled() {
        event("");
        long id = alerts().getFirst().id();
        rig.alerts.ack(id);
        rig.alerts.ack(999);
        assertThat(rig.pageHears("alert_acked", 1)).extracting(d -> d.get("id").longValue()).containsExactly(id);
        assertThat(alerts().getFirst().acked()).isTrue();
    }

    @Test void negativeLimitReturnsNothing() {
        event("");
        event("");
        event("");
        assertThat(rig.alerts.list(-1)).isEmpty();
        assertThat(rig.alerts.list(2)).hasSize(2);
    }

    @Test void pirThenCameraIsOneAlertWithPicture() throws Exception {
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        pirSeesAPerson();
        rig.clock.set(1005);
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        rig.alerts.onCameraPerson(JPEG);
        rig.alerts.onCameraPerson(JPEG);
        assertThat(alerts()).singleElement().satisfies(a -> {
            assertThat(a.source()).isEqualTo("pir+camera");
            assertThat(a.ts()).isEqualTo(1000);
            assertThat(Files.readAllBytes(rig.alerts.picture(a.id()).orElseThrow())).isEqualTo(JPEG);
        });
        assertThat(pictures()).isEqualTo(1);
        assertThat(rig.pageHears("alert", 2)).as("chỉ báo lại khi có gì mới").hasSize(2);
    }

    @Test void personAfter30SecondsIsANewAlert() {
        pirSeesAPerson();
        rig.clock.set(1030);
        pirSeesAPerson();
        assertThat(alerts()).hasSize(1);
        rig.clock.set(1061);
        pirSeesAPerson();
        assertThat(alerts()).hasSize(2);
    }

    /** Giống quy tắc của PIR trên firmware: ở mặt đất thì người đứng quanh là chủ của UAV. */
    @Test void cameraIsQuietUnlessTheUavIsFlying() {
        rig.alerts.onCameraPerson(JPEG);
        for (String state : List.of("IDLE", "EMERGENCY")) {
            rig.telemetry(Map.of("state", state));
            rig.alerts.onCameraPerson(JPEG);
        }
        rig.telemetry(Map.of("state", "PATROL"));
        rig.clock.advance(11);                              // mất liên lạc
        rig.alerts.onCameraPerson(JPEG);
        assertThat(alerts()).isEmpty();
    }

    @Test void pagesSeeWhetherThereIsAPictureNotItsName() {
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        rig.alerts.onCameraPerson(JPEG);
        var shown = rig.pageHears("alert", 1).getFirst();
        assertThat(shown.propertyNames()).containsExactlyInAnyOrder("id", "uav", "ts", "kind", "level", "lat", "lon",
                "message", "acked", "source", "snapshot");
        assertThat(shown.get("snapshot").booleanValue()).isTrue();
        assertThat(Fakes.JSON.writeValueAsString(alerts())).doesNotContain(".jpg");
    }
}
