package vn.nhom7.uav.ws;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;
import vn.nhom7.uav.Settings;

/** Phát tin cho mọi phần mềm đang mở. Mỗi trang có hàng đợi riêng nên trang chậm không làm trang khác chờ. */
@Component
public class Broadcaster {
    private static final int QUEUE = 64;
    private static final long STUCK = Duration.ofSeconds(2).toNanos();
    private static final int TRY_AGAIN = 1013;

    private record Message(String type, String uav, Object data) {}

    private class Page {
        private static final String END = new String("hết");

        private final Peer peer;
        private final BlockingQueue<String> waiting = new ArrayBlockingQueue<>(QUEUE);
        private volatile long sendingSince;         // 0 là đang rảnh

        Page(Peer peer) {
            this.peer = peer;
        }

        void run() {
            try {
                for (String text = waiting.take(); text != END; text = waiting.take()) {
                    sendingSince = System.nanoTime() | 1;
                    peer.sendText(text);
                    sendingSince = 0;
                }
            } catch (Exception e) {
                drop(this);
            }
        }

        boolean offer(String text) {
            long since = sendingSince;
            return (since == 0 || System.nanoTime() - since < STUCK) && waiting.offer(text);
        }

        void stop() {
            waiting.clear();
            waiting.offer(END);
        }
    }

    private final Map<Peer, Page> pages = new ConcurrentHashMap<>();
    private final Settings settings;
    private final JsonMapper json;

    public Broadcaster(Settings settings, JsonMapper json) {
        this.settings = settings;
        this.json = json;
    }

    public String message(String type, Object data) {
        return json.writeValueAsString(new Message(type, settings.uavId(), data));
    }

    /** Các tin trong first tới trang trước mọi tin phát sau đó. */
    public void add(Peer peer, List<String> first) {
        Page page = new Page(peer);
        page.waiting.addAll(first);
        pages.put(peer, page);
        Thread.ofVirtual().name("phat-tin").start(page::run);
    }

    public void remove(Peer peer) {
        Page page = pages.remove(peer);
        if (page != null) {
            page.stop();
        }
    }

    /** Chỉ xếp hàng rồi trả về ngay, nên được gọi trong lúc giữ khóa của UavStateService. */
    public void broadcast(String type, Object data) {
        String text = message(type, data);
        for (Page page : pages.values()) {
            if (!page.offer(text)) {
                drop(page);
            }
        }
    }

    /** Đóng để trang biết mà nối lại, thay vì đứng im. */
    private void drop(Page page) {
        if (pages.remove(page.peer, page)) {
            page.stop();
            page.peer.close(TRY_AGAIN);
        }
    }

    public int size() {
        return pages.size();
    }
}
