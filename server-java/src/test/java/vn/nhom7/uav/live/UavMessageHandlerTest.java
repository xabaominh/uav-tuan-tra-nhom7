package vn.nhom7.uav.live;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.awaitility.Awaitility.await;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.Fakes.FakePeer;
import vn.nhom7.uav.Fakes.MutableClock;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.TestSettings;
import vn.nhom7.uav.ws.Broadcaster;

class UavMessageHandlerTest {
    static final String AT_HOME = "\"lat\":21.0639,\"lon\":105.7879,\"alt\":0,\"state\":\"IDLE\"";

    @TempDir Path dir;
    final MutableClock clock = new MutableClock();
    final FakePeer page = new FakePeer();
    LiveState live;
    UavMessageHandler handler;

    @BeforeEach void open() {
        Settings settings = TestSettings.in(dir);
        Broadcaster broadcaster = new Broadcaster(settings, Fakes.JSON);
        broadcaster.add(page, List.of());
        live = new LiveState(settings, clock);
        handler = new UavMessageHandler(live, broadcaster, Fakes.JSON, clock);
    }

    void receive(String tail, String json) {
        handler.handle("uav/thu/" + tail, json.getBytes(StandardCharsets.UTF_8));
    }

    List<JsonNode> pageHears(String type, int count) {
        await().atMost(2, SECONDS).until(() -> page.texts(type).size() >= count);
        return page.texts(type);
    }

    @Test void badMessagesAreDropped() {
        for (String tail : List.of("telemetry", "event", "status", "ack", "la")) {
            for (String json : List.of("", "x", "5", "[]", "{}", "null",
                    "{\"lat\":NaN,\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":1e999,\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":\"x\",\"lon\":105,\"alt\":0,\"state\":\"IDLE\"}",
                    "{\"lat\":21,\"lon\":105,\"alt\":0}")) {
                assertThatCode(() -> receive(tail, json)).doesNotThrowAnyException();
            }
        }
        assertThat(live.online()).isFalse();
        assertThat(page.texts()).isEmpty();
    }

    @Test void clockOfTheUavIsNotSentToPages() {
        receive("telemetry", "{" + AT_HOME + ",\"ms\":5000,\"roll\":1.5}");
        JsonNode seen = pageHears("telemetry", 1).getFirst();
        assertThat(seen.has("ms")).isFalse();
        assertThat(seen.get("roll").doubleValue()).isEqualTo(1.5);
        assertThat(seen.get("ts").doubleValue()).isEqualTo(1000);
        assertThat(live.view().has("ms")).isFalse();
    }

    @Test void pagesHearOnceWhenTheUavGoesAndComesBack() {
        receive("telemetry", "{" + AT_HOME + "}");
        receive("telemetry", "{" + AT_HOME + "}");
        clock.advance(9.5);
        handler.beat();
        clock.advance(0.5);
        handler.beat();
        handler.beat();
        receive("telemetry", "{" + AT_HOME + "}");
        assertThat(pageHears("status", 3)).extracting(d -> d.get("online").booleanValue()).containsExactly(true, false, true);
    }

    @Test void brokerSaysTheUavIsGone() {
        receive("telemetry", "{" + AT_HOME + "}");
        receive("status", "{\"online\":false}");
        assertThat(live.online()).isFalse();
        assertThat(pageHears("status", 2)).extracting(d -> d.get("online").booleanValue()).containsExactly(true, false);
    }
}
