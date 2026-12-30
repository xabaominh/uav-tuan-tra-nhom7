package vn.nhom7.uav.ws;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;

import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.Fakes.FakePeer;
import vn.nhom7.uav.TestSettings;

class BroadcasterTest {
    @TempDir Path dir;

    Broadcaster broadcaster() {
        return new Broadcaster(TestSettings.in(dir), Fakes.JSON);
    }

    @Test void messageHasTypeUavAndData() {
        assertThat(Fakes.JSON.readTree(broadcaster().message("status", Map.of("online", true))))
                .isEqualTo(Fakes.JSON.readTree("{\"type\":\"status\",\"uav\":\"thu\",\"data\":{\"online\":true}}"));
    }

    @Test void slowPageIsClosedAndOthersKeepReceiving() throws Exception {
        Broadcaster broadcaster = broadcaster();
        FakePeer slow = new FakePeer().hang(), fast = new FakePeer();
        broadcaster.add(slow, List.of());
        broadcaster.add(fast, List.of());
        for (int i = 0; i < 6; i++) {
            broadcaster.broadcast("telemetry", Map.of("i", i));
            Thread.sleep(500);
        }
        assertThat(slow.closeCode()).isEqualTo(1013);
        assertThat(fast.texts()).hasSize(6);
        assertThat(fast.closeCode()).isNull();
        assertThat(broadcaster.size()).isEqualTo(1);
    }

    @Test void broadcastNeverWaitsForAPeer() {
        Broadcaster broadcaster = broadcaster();
        for (int i = 0; i < 5; i++) {
            broadcaster.add(new FakePeer().hang(), List.of());
        }
        long start = System.nanoTime();
        broadcaster.broadcast("telemetry", Map.of());
        assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofMillis(100));
    }

    @Test void pageThatVanishesIsRemoved() {
        Broadcaster broadcaster = broadcaster();
        broadcaster.add(new FakePeer().broken(), List.of());
        broadcaster.broadcast("telemetry", Map.of());
        await().atMost(2, SECONDS).untilAsserted(() -> assertThat(broadcaster.size()).isZero());
    }

    /** Hơn 64 tin chưa gửi được thì trang đã trễ quá xa, nối lại sẽ nhanh hơn. */
    @Test void pageTooFarBehindIsClosedAtOnce() {
        Broadcaster broadcaster = broadcaster();
        FakePeer slow = new FakePeer().hang();
        broadcaster.add(slow, List.of());
        for (int i = 0; i < 70; i++) {
            broadcaster.broadcast("telemetry", Map.of("i", i));
        }
        assertThat(slow.closeCode()).isEqualTo(1013);
    }

    @Test void firstMessagesComeBeforeTheRest() {
        Broadcaster broadcaster = broadcaster();
        FakePeer page = new FakePeer();
        broadcaster.add(page, List.of("một", "hai"));
        broadcaster.broadcast("telemetry", Map.of());
        await().atMost(2, SECONDS).until(() -> page.texts().size() == 3);
        assertThat(page.texts()).startsWith("một", "hai");
    }
}
