package vn.nhom7.uav.ws;

import java.io.IOException;
import java.time.Clock;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.schedule.Beat;

/**
 * Tìm các kết nối chết mà không kịp báo, như laptop ngủ hay mất WiFi. Tomcat không tự hỏi thăm,
 * nên thiếu phần này thì camera sẽ báo bận mãi.
 */
@Component
public class SocketHealth implements Beat {
    private static final int PING_EVERY = 20;
    private static final int DEAD_AFTER = 40;

    private static class Tracked {
        final Runnable onDead;
        volatile double heard;
        volatile double pinged;

        Tracked(Runnable onDead, double now) {
            this.onDead = onDead;
            heard = pinged = now;
        }
    }

    private final Map<Peer, Tracked> peers = new ConcurrentHashMap<>();
    private final Clock clock;

    public SocketHealth(Clock clock) {
        this.clock = clock;
    }

    public void track(Peer peer, Runnable onDead) {
        peers.put(peer, new Tracked(onDead, Times.now(clock)));
    }

    /** Bên kia vừa lên tiếng. */
    public void pong(Peer peer) {
        Tracked t = peers.get(peer);
        if (t != null) {
            t.heard = Times.now(clock);
        }
    }

    public void untrack(Peer peer) {
        peers.remove(peer);
    }

    @Override
    public void beat() {
        double now = Times.now(clock);
        peers.forEach((peer, t) -> {
            if (now - t.heard > DEAD_AFTER) {
                if (peers.remove(peer, t)) {
                    t.onDead.run();
                }
            } else if (now - t.pinged >= PING_EVERY) {
                t.pinged = now;
                Thread.ofVirtual().start(() -> {
                    try {
                        peer.ping();
                    } catch (IOException | RuntimeException e) {
                        // không gửi được thì cũng không có trả lời, lần sau sẽ bị bỏ
                    }
                });
            }
        });
    }
}
