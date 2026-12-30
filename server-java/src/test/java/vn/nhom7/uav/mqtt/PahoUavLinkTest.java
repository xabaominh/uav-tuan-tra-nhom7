package vn.nhom7.uav.mqtt;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;

import java.net.InetAddress;
import java.net.ServerSocket;
import java.nio.file.Path;
import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.Fakes;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.TestSettings;

class PahoUavLinkTest {
    @TempDir Path dir;

    @Test void startsWithoutBrokerAndConnectsLater() throws Exception {
        int port;
        try (ServerSocket free = new ServerSocket(0)) {
            port = free.getLocalPort();
        }
        Settings s = TestSettings.in(dir);
        Settings settings = new Settings(s.adminUser(), s.adminPass(), s.uavId(), s.uavName(), s.dbPath(), s.snapDir(), s.sim(),
                s.offlineAfter(), "127.0.0.1", port, false, "", "", s.model(), s.webDist());
        try (PahoUavLink link = new PahoUavLink(settings, Fakes.JSON)) {
            long start = System.nanoTime();
            link.start((topic, payload) -> { });
            assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofSeconds(1));
            assertThat(link.connected()).isFalse();
            link.publish("command", "x", 1);        // chưa nối thì bỏ, không được ném lỗi
            Thread.sleep(3000);
            CountDownLatch accepted = new CountDownLatch(1);
            try (ServerSocket broker = new ServerSocket(port, 5, InetAddress.getByName("127.0.0.1"))) {
                Thread.ofVirtual().start(() -> {
                    try (var socket = broker.accept()) {
                        accepted.countDown();
                    } catch (Exception ignored) {
                        // bài thử đã đóng cổng
                    }
                });
                assertThat(accepted.await(10, SECONDS)).isTrue();
            }
        }
    }
}
