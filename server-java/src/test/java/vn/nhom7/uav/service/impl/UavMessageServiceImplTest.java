package vn.nhom7.uav.service.impl;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;

import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;

class UavMessageServiceImplTest {
    static final String AT_HOME = "\"lat\":21.0639,\"lon\":105.7879,\"alt\":0,\"state\":\"IDLE\"";

    @TempDir Path dir;
    Rig rig;

    @BeforeEach void open() {
        rig = new Rig(dir);
    }

    @AfterEach void close() {
        rig.close();
    }

    @Test void badMessagesAreDropped() {
        for (String tail : List.of("telemetry", "event", "status", "ack", "la")) {
            for (String json : List.of("", "x", "5", "[]", "{}", "null",
                    "{\"lat\":NaN,\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":1e999,\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":\"x\",\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":21,\"lon\":105,\"alt\":0}")) {
                assertThatCode(() -> rig.receive(tail, json)).doesNotThrowAnyException();
            }
        }
        assertThat(rig.live.online()).isFalse();
        assertThat(rig.page.texts()).isEmpty();
    }

    @Test void clockOfTheUavIsNotSentToPages() {
        rig.receive("telemetry", "{" + AT_HOME + ",\"ms\":5000,\"roll\":1.5}");
        JsonNode seen = rig.pageHears("telemetry", 1).getFirst();
        assertThat(seen.has("ms")).isFalse();
        assertThat(seen.get("roll").doubleValue()).isEqualTo(1.5);
        assertThat(seen.get("ts").doubleValue()).isEqualTo(1000);
        assertThat(rig.live.view().has("ms")).isFalse();
    }

    @Test void pagesHearOnceWhenTheUavGoesAndComesBack() {
        rig.receive("telemetry", "{" + AT_HOME + "}");
        rig.receive("telemetry", "{" + AT_HOME + "}");
        rig.clock.advance(9.5);
        rig.handler.beat();
        rig.clock.advance(0.5);
        rig.handler.beat();
        rig.handler.beat();
        rig.receive("telemetry", "{" + AT_HOME + "}");
        assertThat(rig.pageHears("status", 3)).extracting(d -> d.get("online").booleanValue()).containsExactly(true, false, true);
    }

    @Test void brokerSaysTheUavIsGone() {
        rig.receive("telemetry", "{" + AT_HOME + "}");
        rig.receive("status", "{\"online\":false}");
        assertThat(rig.live.online()).isFalse();
        assertThat(rig.pageHears("status", 2)).extracting(d -> d.get("online").booleanValue()).containsExactly(true, false);
    }
}
