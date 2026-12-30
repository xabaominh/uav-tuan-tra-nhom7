package vn.nhom7.uav.service.impl;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class FlightServiceImplTest {
    @TempDir Path dir;
    Rig rig;

    @BeforeEach void open() {
        rig = new Rig(dir);
    }

    @AfterEach void close() {
        rig.close();
    }

    void at(double seconds, Map<String, Object> telemetry) {
        rig.clock.set(seconds);
        rig.telemetry(telemetry);
    }

    static final Map<String, Object> PATROL = Map.of("state", "PATROL", "alt", 10);

    List<Map<String, Object>> flights() {
        return rig.db.jdbc().sql("SELECT * FROM flights ORDER BY id DESC").query().listOfRows();
    }

    int samples() {
        return rig.db.jdbc().sql("SELECT COUNT(*) FROM telemetry").query(Integer.class).single();
    }

    @Test void estopOnGroundIsNotAFlight() {
        for (String state : List.of("IDLE", "EMERGENCY", "EMERGENCY", "IDLE")) {
            rig.telemetry(Map.of("state", state));
        }
        assertThat(flights()).isEmpty();
    }

    @Test void emergencyInTheAirStaysInTheFlight() {
        rig.telemetry(PATROL);
        rig.telemetry(Map.of("state", "EMERGENCY", "alt", 5));
        rig.telemetry();
        assertThat(flights()).hasSize(1);
        assertThat(samples()).isEqualTo(2);
    }

    @Test void flightEndsAtLastSampleWhenUavDisappears() {
        at(1000, PATROL);
        at(1020, PATROL);
        at(4600, Map.of());                 // một tiếng sau UAV mới có lại, đang ở mặt đất
        assertThat(flights()).extracting(f -> f.get("started"), f -> f.get("ended")).containsExactly(tuple(1000.0, 1020.0));
    }

    @Test void uavBackAfterLongSilenceStartsNewFlight() {
        at(1000, PATROL);
        at(1060, PATROL);                   // mất sóng ngắn thì vẫn là chuyến cũ
        at(4600, PATROL);
        assertThat(flights()).extracting(f -> f.get("started"), f -> f.get("ended"))
                .containsExactly(tuple(4600.0, null), tuple(1000.0, 1060.0));
    }

    @Test void flightOfMissingUavDoesNotStayOpen() {
        at(1000, PATROL);
        rig.clock.set(1060);
        rig.flights.beat();
        assertThat(flights().getFirst().get("ended")).isNull();
        rig.clock.set(1200);
        rig.flights.beat();
        assertThat(flights().getFirst().get("ended")).isEqualTo(1000.0);
    }

    @Test void liveDataFlowsWhileDatabaseBusy() throws Exception {
        Duration took = rig.whileDatabaseBusy(() -> {
            rig.telemetry(Map.of("state", "PATROL", "alt", 12));
            rig.receive("ack", "{\"cmd_id\":\"c1\",\"ok\":true}");
        });
        assertThat(rig.pageHears("telemetry", 1).getFirst().get("alt").doubleValue()).isEqualTo(12);
        assertThat(rig.pageHears("ack", 1).getFirst().get("cmd_id").asString()).isEqualTo("c1");
        assertThat(took).as("máy chủ đứng").isLessThan(Duration.ofSeconds(2));
    }

    /** Mở lại máy chủ lúc UAV vẫn đang bay. */
    void restart(double seconds) {
        rig.close();
        rig = new Rig(dir);
        rig.clock.set(seconds);
        rig.flights.resume();
    }

    @Test void restartWithin120SecondsContinuesTheFlight() {
        at(1000, PATROL);
        long oldId = rig.live.flightId();
        restart(1100);
        assertThat(rig.live.flightId()).isEqualTo(oldId);
        rig.telemetry(PATROL);
        assertThat(flights()).hasSize(1);
        assertThat(samples()).isEqualTo(2);
    }

    @Test void restartLaterClosesTheFlight() {
        at(1000, PATROL);
        restart(1121);
        assertThat(rig.live.flightId()).isNull();
        assertThat(flights().getFirst().get("ended")).isEqualTo(1000.0);
    }

    /** Bản tin thiếu tốc độ hay pin vẫn phải được lưu, chỉ trống ô đó. */
    @Test void missingFieldsAreStoredAsEmpty() {
        rig.receive("telemetry", "{\"state\":\"PATROL\",\"lat\":21,\"lon\":105,\"alt\":10}");
        assertThat(rig.db.jdbc().sql("SELECT * FROM telemetry").query().singleRow())
                .containsEntry("speed", null).containsEntry("battery", null).containsEntry("alt", 10.0);
    }
}
