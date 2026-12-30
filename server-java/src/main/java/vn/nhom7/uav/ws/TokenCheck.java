package vn.nhom7.uav.ws;

import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.ServerHttpRequest;
import org.springframework.http.server.ServerHttpResponse;
import org.springframework.http.server.ServletServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.WebSocketHandler;
import org.springframework.web.socket.server.HandshakeInterceptor;
import vn.nhom7.uav.auth.SessionStore;

/** Trình duyệt không gắn được header vào WebSocket nên token nằm ở ?token=. Sai thì 403 ngay lúc bắt tay. */
@Component
public class TokenCheck implements HandshakeInterceptor {
    private final SessionStore sessions;

    TokenCheck(SessionStore sessions) {
        this.sessions = sessions;
    }

    @Override
    public boolean beforeHandshake(ServerHttpRequest request, ServerHttpResponse response, WebSocketHandler handler,
                                   Map<String, Object> attributes) {
        String token = ((ServletServerHttpRequest) request).getServletRequest().getParameter("token");
        if (sessions.find(token).isPresent()) {
            return true;
        }
        response.setStatusCode(HttpStatus.FORBIDDEN);
        return false;
    }

    @Override
    public void afterHandshake(ServerHttpRequest request, ServerHttpResponse response, WebSocketHandler handler, Exception e) {
        // không có gì phải dọn
    }
}
