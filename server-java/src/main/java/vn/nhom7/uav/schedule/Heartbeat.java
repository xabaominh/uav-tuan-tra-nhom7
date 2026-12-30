package vn.nhom7.uav.schedule;

import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/** Có lịch riêng, không dùng @Scheduled: bộ lập lịch của Spring WebSocket có thể chiếm chỗ bộ mặc định. */
@Component
public class Heartbeat implements AutoCloseable {
    private static final Logger log = LoggerFactory.getLogger(Heartbeat.class);
    private static final int EVERY = 2;

    private final ScheduledExecutorService timer =
            Executors.newSingleThreadScheduledExecutor(Thread.ofPlatform().daemon().name("nhip").factory());
    private final List<Beat> beats;

    public Heartbeat(List<Beat> beats) {
        this.beats = beats;
    }

    public void start() {
        timer.scheduleWithFixedDelay(this::beatAll, EVERY, EVERY, TimeUnit.SECONDS);
    }

    private void beatAll() {
        for (Beat beat : beats) {
            try {
                beat.beat();
            } catch (RuntimeException e) {      // lọt ra ngoài thì lịch dừng mãi mãi
                log.warn("Một việc trong nhịp máy chủ bị lỗi: {}", e.toString());
            }
        }
    }

    @Override
    public void close() {
        timer.shutdownNow();
    }
}
