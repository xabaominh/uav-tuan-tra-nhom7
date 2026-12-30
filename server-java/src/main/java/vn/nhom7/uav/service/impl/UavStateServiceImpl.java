package vn.nhom7.uav.service.impl;

import java.time.Clock;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.service.UavStateService;

/** Các trường được dùng chung giữa các lớp trong gói này, và chỉ được đọc hay đổi trong locked(). */
@Service
public class UavStateServiceImpl implements UavStateService {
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

    public UavStateServiceImpl(Settings settings, Clock clock) {
        offlineAfter = settings.offlineAfter();
        this.clock = clock;
    }

    @Override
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

    @Override
    public boolean online() {
        return locked(() -> declared && Times.now(clock) - lastSeen < offlineAfter);
    }

    @Override
    public Long flightId() {
        return locked(() -> flightId);
    }

    @Override
    public ObjectNode view() {
        return locked(() -> {
            ObjectNode view = state.deepCopy();
            view.put("online", online());
            view.set("mission", mission);
            return view;
        });
    }
}
