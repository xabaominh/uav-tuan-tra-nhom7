package vn.nhom7.uav.camera;

import java.time.Duration;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.Deque;
import java.util.List;
import java.util.function.Consumer;
import java.util.function.Supplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** Tìm người trong ảnh mới nhất của một nguồn camera, từ lúc nguồn đó tới cho tới lúc nó đi. */
class DetectionLoop {
    private static final Logger log = LoggerFactory.getLogger(DetectionLoop.class);
    private static final long EVERY = Duration.ofMillis(100).toNanos();     // bằng nhịp ảnh để khung bám sát người
    private static final int NEED = 3;              // thấy người trong 3 trên 4 lần gần nhất thì báo
    private static final int OF = 4;
    private static final double SURE = 0.75;        // hoặc một lần thấy rõ như thế này, vì máy yếu gửi được ít ảnh

    private final Supplier<byte[]> latest;
    private final PersonDetector detector;
    private final Consumer<List<Box>> onBoxes;
    private final Consumer<byte[]> onPerson;
    private volatile boolean stopped;

    private final Deque<Boolean> recent = new ArrayDeque<>();
    private List<Box> before = List.of();

    DetectionLoop(Supplier<byte[]> latest, PersonDetector detector, Consumer<List<Box>> onBoxes, Consumer<byte[]> onPerson) {
        this.latest = latest;
        this.detector = detector;
        this.onBoxes = onBoxes;
        this.onPerson = onPerson;
    }

    /** Luồng thường chứ không phải luồng ảo: mô hình chạy ngoài Java nên sẽ giữ chặt luồng bên dưới. */
    void start() {
        Thread.ofPlatform().daemon().name("nhan-dien").start(this::run);
    }

    void stop() {
        stopped = true;
    }

    private void run() {
        byte[] seen = null;
        while (!stopped) {
            long start = System.nanoTime();
            byte[] jpeg = latest.get();
            if (jpeg != null && jpeg != seen) {
                seen = jpeg;
                look(jpeg);
            }
            // Nghỉ ít nhất bằng thời gian vừa tính, để máy yếu không bị chiếm hết CPU
            long spent = System.nanoTime() - start;
            try {
                Thread.sleep(Duration.ofNanos(Math.max(spent, Math.max(EVERY - spent, EVERY / 10))));
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    /** Máy chủ Linux thiếu phông chữ thì không vẽ được. Ảnh không có khung vẫn hơn là không báo có người. */
    private byte[] drawn(byte[] jpeg, List<Box> boxes) {
        try {
            return detector.draw(jpeg, boxes);
        } catch (Exception | LinkageError | InternalError e) {
            log.warn("Không vẽ được khung lên ảnh: {}", e.toString());
            return jpeg;
        }
    }

    private void look(byte[] jpeg) {
        List<Box> boxes;
        try {
            boxes = detector.find(jpeg);
        } catch (Exception e) {
            log.warn("Không nhận diện được ảnh: {}", e.toString());
            boxes = List.of();
        }
        if (stopped) {
            return;
        }
        if (!boxes.isEmpty() || !before.isEmpty()) {
            onBoxes.accept(boxes);
        }
        before = boxes;
        recent.add(!boxes.isEmpty());
        if (recent.size() > OF) {
            recent.remove();
        }
        if (!boxes.isEmpty() && (Collections.frequency(recent, true) >= NEED || boxes.stream().anyMatch(b -> b.score() >= SURE))) {
            try {
                onPerson.accept(drawn(jpeg, boxes));
            } catch (Exception e) {             // hỏng một lần báo, vẫn phải nhận diện tiếp
                log.warn("Không báo được có người: {}", e.toString());
            }
        }
    }
}
