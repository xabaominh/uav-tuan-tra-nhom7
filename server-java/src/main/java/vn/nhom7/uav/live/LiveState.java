package vn.nhom7.uav.live;

import java.time.Clock;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;

/**
 * Trạng thái đang chạy, dùng chung cho các lớp trong gói này. Mọi lần đọc và đổi đều nằm trong locked().
 * Trong khóa được ghi cơ sở dữ liệu và xếp tin cho các trang. Không được gửi WebSocket, chạy mô hình hay ngủ,
 * vì lệnh dừng khẩn cấp cũng phải chờ khóa này.
 */
@Component
public class LiveState {
    private final ReentrantLock lock = new ReentrantLock();
    private final double offlineAfter;
    private final Clock clock;

    ObjectNode state = JsonNodeFactory.instance.objectNode();       // telemetry mới nhất, thay cả gói chứ không sửa
    double lastSeen;
    Long uavMs;             // đồng hồ của UAV (ms từ lúc mở máy) trong telemetry mới nhất
    boolean declared;       // giá trị online gần nhất từ chủ đề status
    boolean announced;      // giá trị online đã báo cho các phần mềm
    Long flightId;          // chuyến bay đang ghi
    JsonNode mission;       // lộ trình UAV đã nhận gần nhất, để website mở lại vẫn vẽ được
    final Deque<JsonNode> events = new ArrayDeque<>();  // các cảnh báo có id mà UAV vừa gửi, để báo đã nhận và bỏ bản gửi lại

    public LiveState(Settings settings, Clock clock) {
        offlineAfter = settings.offlineAfter();
        this.clock = clock;
    }

    public <T> T locked(Supplier<T> work) {
        lock.lock();
        try {
            return work.get();
        } finally {
            lock.unlock();
        }
    }

    void locked(Runnable work) {
        locked(() -> {
            work.run();
            return null;
        });
    }

    public boolean online() {
        return locked(() -> declared && Times.now(clock) - lastSeen < offlineAfter);
    }

    public Long flightId() {
        return locked(() -> flightId);
    }

    /** Trạng thái cho GET /api/uavs/{id}/state. */
    public ObjectNode view() {
        return locked(() -> {
            ObjectNode view = state.deepCopy();
            view.put("online", online());
            view.set("mission", mission);
            return view;
        });
    }
}
