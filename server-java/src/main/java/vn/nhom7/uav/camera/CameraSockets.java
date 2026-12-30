package vn.nhom7.uav.camera;

import java.nio.ByteBuffer;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.ServerHttpRequest;
import org.springframework.http.server.ServerHttpResponse;
import org.springframework.http.server.ServletServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.BinaryMessage;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.PongMessage;
import org.springframework.web.socket.WebSocketHandler;
import org.springframework.web.socket.WebSocketSession;
import org.springframework.web.socket.handler.AbstractWebSocketHandler;
import org.springframework.web.socket.server.HandshakeInterceptor;
import vn.nhom7.uav.ws.Peer;
import vn.nhom7.uav.ws.SocketHealth;
import vn.nhom7.uav.ws.SpringPeer;

/** /ws/camera/in là nguồn gửi từng ảnh JPEG lên, /ws/camera là người xem. */
@Component
public class CameraSockets {
    /** Mặc định của Tomcat là 8 kB nên ảnh thật nào cũng làm rớt kết nối. */
    private static final int MAX_MESSAGE = 1_000_000;

    private final CameraHub hub;
    private final SocketHealth health;

    CameraSockets(CameraHub hub, SocketHealth health) {
        this.hub = hub;
        this.health = health;
    }

    public WebSocketHandler source() {
        return new Socket() {
            @Override
            void opened(WebSocketSession session, Peer peer) {
                session.setBinaryMessageSizeLimit(MAX_MESSAGE);
                hub.attach(peer, (String) session.getAttributes().get("source"));
            }

            @Override
            protected void handleBinaryMessage(WebSocketSession session, BinaryMessage message) {
                ByteBuffer payload = message.getPayload();
                byte[] jpeg = new byte[payload.remaining()];
                payload.get(jpeg);
                health.pong(peer(session));         // đang gửi ảnh thì còn sống, dù mạng chậm chưa kịp trả lời
                hub.frame(peer(session), jpeg);
            }

            @Override
            void closed(Peer peer) {
                hub.detach(peer);
            }
        };
    }

    public WebSocketHandler viewer() {
        return new Socket() {
            @Override
            void opened(WebSocketSession session, Peer peer) {
                hub.watch(peer);
            }

            @Override
            void closed(Peer peer) {
                hub.unwatch(peer);
            }
        };
    }

    /** Từ chối nguồn mới khi camera đang bận, trừ khi có force=1 để giành quyền phát. */
    public HandshakeInterceptor sourceCheck() {
        return new HandshakeInterceptor() {
            @Override
            public boolean beforeHandshake(ServerHttpRequest request, ServerHttpResponse response, WebSocketHandler handler,
                                           Map<String, Object> attributes) {
                var query = ((ServletServerHttpRequest) request).getServletRequest();
                if (hub.busy() && !"1".equals(query.getParameter("force"))) {
                    response.setStatusCode(HttpStatus.FORBIDDEN);
                    return false;
                }
                String name = query.getParameter("source");
                attributes.put("source", name == null ? "3d" : name);
                return true;
            }

            @Override
            public void afterHandshake(ServerHttpRequest request, ServerHttpResponse response, WebSocketHandler handler, Exception e) {
                // không có gì phải dọn
            }
        };
    }

    private abstract class Socket extends AbstractWebSocketHandler {
        abstract void opened(WebSocketSession session, Peer peer);

        abstract void closed(Peer peer);

        Peer peer(WebSocketSession session) {
            return (Peer) session.getAttributes().get("peer");
        }

        @Override
        public void afterConnectionEstablished(WebSocketSession session) {
            Peer peer = new SpringPeer(session);
            session.getAttributes().put("peer", peer);
            opened(session, peer);
        }

        @Override
        protected void handlePongMessage(WebSocketSession session, PongMessage message) {
            health.pong(peer(session));
        }

        @Override
        public void afterConnectionClosed(WebSocketSession session, CloseStatus status) {
            closed(peer(session));
        }
    }
}
