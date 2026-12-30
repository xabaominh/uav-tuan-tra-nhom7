package vn.nhom7.uav.ws;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.socket.config.annotation.EnableWebSocket;
import org.springframework.web.socket.config.annotation.WebSocketConfigurer;
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry;

@Configuration
@EnableWebSocket
class WsConfig implements WebSocketConfigurer {
    private final TokenCheck tokenCheck;
    private final LiveSocket live;

    WsConfig(TokenCheck tokenCheck, LiveSocket live) {
        this.tokenCheck = tokenCheck;
        this.live = live;
    }

    @Override
    public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
        registry.addHandler(live, "/ws").addInterceptors(tokenCheck).setAllowedOriginPatterns("*");
    }
}
