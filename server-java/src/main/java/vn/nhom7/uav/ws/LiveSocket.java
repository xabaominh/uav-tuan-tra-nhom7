package vn.nhom7.uav.ws;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.PongMessage;
import org.springframework.web.socket.WebSocketSession;
import org.springframework.web.socket.handler.AbstractWebSocketHandler;
import vn.nhom7.uav.live.LiveState;

/** /ws: số liệu, cảnh báo và kết quả lệnh cho website, app và desktop. */
@Component
class LiveSocket extends AbstractWebSocketHandler {
    private static final int GONE = 1011;

    private final LiveState live;
    private final Broadcaster broadcaster;
    private final SocketHealth health;

    LiveSocket(LiveState live, Broadcaster broadcaster, SocketHealth health) {
        this.live = live;
        this.broadcaster = broadcaster;
        this.health = health;
    }

    @Override
    public void afterConnectionEstablished(WebSocketSession session) {
        Peer peer = new SpringPeer(session);
        session.getAttributes().put("peer", peer);
        Map<String, Object> camera = new HashMap<>(Map.of("on", false, "detector", false));
        camera.put("source", null);
        // Trong khóa, để không có thay đổi nào lọt vào giữa lúc đọc trạng thái và lúc bắt đầu nghe
        live.locked(() -> {
            broadcaster.add(peer, List.of(broadcaster.message("status", Map.of("online", live.online())),
                    broadcaster.message("camera", camera)));
            return null;
        });
        health.track(peer, () -> {
            broadcaster.remove(peer);
            peer.close(GONE);
        });
    }

    @Override
    protected void handlePongMessage(WebSocketSession session, PongMessage message) {
        health.pong((Peer) session.getAttributes().get("peer"));
    }

    @Override
    public void afterConnectionClosed(WebSocketSession session, CloseStatus status) {
        Peer peer = (Peer) session.getAttributes().get("peer");
        health.untrack(peer);
        broadcaster.remove(peer);
    }
}
