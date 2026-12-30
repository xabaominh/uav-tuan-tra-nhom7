package vn.nhom7.uav.schedule;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;
import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;

class HeartbeatTest {
    /** Mất nhịp máy chủ thì UAV tự quay về, nên một việc hỏng không được làm nhịp dừng. */
    @Test void oneBrokenBeatDoesNotStopTheOthers() throws Exception {
        CountDownLatch twice = new CountDownLatch(2);
        Beat broken = () -> { throw new IllegalStateException("hỏng"); };
        try (Heartbeat heartbeat = new Heartbeat(List.of(broken, twice::countDown))) {
            heartbeat.start();
            assertThat(twice.await(7, SECONDS)).isTrue();
        }
    }
}
