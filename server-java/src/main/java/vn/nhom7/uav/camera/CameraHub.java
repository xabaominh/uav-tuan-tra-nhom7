package vn.nhom7.uav.camera;

import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.service.AlertService;
import vn.nhom7.uav.service.UavStateService;
import vn.nhom7.uav.ws.Broadcaster;
import vn.nhom7.uav.ws.Peer;
import vn.nhom7.uav.ws.SocketHealth;

/**
 * Một nguồn gửi ảnh JPEG lên, máy chủ phát lại cho mọi phần mềm và tìm người trong ảnh.
 * Nguồn hiện nay là camera ảo trên website hoặc trong Webots. Camera thật chỉ cần gửi JPEG vào cùng /ws/camera/in.
 */
@Component
public class CameraHub {
    private static final int MAX_FRAME = 500_000;       // byte
    private static final Set<String> SOURCES = Set.of("3d", "webots", "webcam", "video");
    private static final int TAKEN_OVER = 4409;
    private static final int GONE = 1011;
    private static final int TRY_AGAIN = 1013;

    private static class Source {
        final Peer peer;
        final String name;
        volatile byte[] latest;
        DetectionLoop detection;

        Source(Peer peer, String name) {
            this.peer = peer;
            this.name = name;
        }
    }

    private class Viewer {
        final Peer peer;
        final BlockingQueue<byte[]> next = new ArrayBlockingQueue<>(1);
        final Thread sender = Thread.ofVirtual().name("phat-anh").unstarted(this::run);

        Viewer(Peer peer) {
            this.peer = peer;
        }

        /** Người xem chậm thì bỏ ảnh cũ. */
        void offer(byte[] jpeg) {
            while (!next.offer(jpeg)) {
                next.poll();
            }
        }

        void run() {
            try {
                while (true) {
                    peer.sendBytes(next.take());
                }
            } catch (InterruptedException e) {
                // người xem đã rời đi
            } catch (Exception e) {
                unwatch(peer);
                peer.close(TRY_AGAIN);
            }
        }
    }

    private final UavStateService live;
    private final Broadcaster broadcaster;
    private final SocketHealth health;
    private final AlertService alerts;
    private final PersonDetector detector;                          // null thì camera vẫn chạy, chỉ không nhận diện
    private final Map<Peer, Viewer> viewers = new ConcurrentHashMap<>();
    private volatile Source source;                                 // chỉ đổi trong khóa của UavStateService

    public CameraHub(UavStateService live, Broadcaster broadcaster, SocketHealth health, AlertService alerts,
                     Optional<PersonDetector> detector) {
        this.live = live;
        this.broadcaster = broadcaster;
        this.health = health;
        this.alerts = alerts;
        this.detector = detector.orElse(null);
    }

    public boolean busy() {
        return source != null;
    }

    public CameraStatus status() {
        Source s = source;
        return new CameraStatus(s != null, s == null ? null : s.name, detector != null);
    }

    /** Mỗi lúc chỉ một nguồn: nguồn tới sau được giữ, nguồn trước bị đóng. */
    public void attach(Peer peer, String name) {
        Source fresh = new Source(peer, SOURCES.contains(name) ? name : "3d");
        if (detector != null) {
            fresh.detection = new DetectionLoop(() -> fresh.latest, detector,
                    boxes -> broadcaster.broadcast("detection", Map.of("boxes", boxes)), alerts::onCameraPerson);
        }
        live.locked(() -> {
            Source old = source;
            source = fresh;
            if (old != null) {
                stop(old);
                old.peer.close(TAKEN_OVER);
            }
            broadcaster.broadcast("camera", status());
            return null;
        });
        health.track(peer, () -> {
            detach(peer);
            peer.close(GONE);
        });
        if (fresh.detection != null) {
            fresh.detection.start();
        }
    }

    public void frame(Peer peer, byte[] jpeg) {
        Source s = source;
        if (s == null || s.peer != peer || jpeg.length > MAX_FRAME
                || jpeg.length < 2 || jpeg[0] != (byte) 0xff || jpeg[1] != (byte) 0xd8) {
            return;
        }
        s.latest = jpeg;
        viewers.values().forEach(v -> v.offer(jpeg));
    }

    public void detach(Peer peer) {
        health.untrack(peer);
        live.locked(() -> {
            Source s = source;
            if (s != null && s.peer == peer) {
                source = null;
                stop(s);
                broadcaster.broadcast("camera", status());
            }
            return null;
        });
    }

    private void stop(Source s) {
        health.untrack(s.peer);
        if (s.detection != null) {
            s.detection.stop();
        }
    }

    public void watch(Peer peer) {
        Viewer viewer = new Viewer(peer);
        Source s = source;
        if (s != null && s.latest != null) {
            viewer.offer(s.latest);         // người vào sau không phải chờ ảnh mới
        }
        viewers.put(peer, viewer);
        viewer.sender.start();
        health.track(peer, () -> {
            unwatch(peer);
            peer.close(GONE);
        });
    }

    public void unwatch(Peer peer) {
        health.untrack(peer);
        Viewer viewer = viewers.remove(peer);
        if (viewer != null) {
            viewer.sender.interrupt();
        }
    }
}
