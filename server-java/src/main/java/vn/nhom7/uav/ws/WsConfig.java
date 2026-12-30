package vn.nhom7.uav.ws;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.socket.config.annotation.EnableWebSocket;
import org.springframework.web.socket.config.annotation.WebSocketConfigurer;
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry;
import vn.nhom7.uav.camera.CameraSockets;

@Configuration
@EnableWebSocket
class WsConfig implements WebSocketConfigurer {
    private final TokenCheck tokenCheck;
    private final LiveSocket live;
    private final CameraSockets camera;

    WsConfig(TokenCheck tokenCheck, LiveSocket live, CameraSockets camera) {
        this.tokenCheck = tokenCheck;
        this.live = live;
        this.camera = camera;
    }

    @Override
    public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
        registry.addHandler(live, "/ws").addInterceptors(tokenCheck).setAllowedOriginPatterns("*");
        registry.addHandler(camera.viewer(), "/ws/camera").addInterceptors(tokenCheck).setAllowedOriginPatterns("*");
        registry.addHandler(camera.source(), "/ws/camera/in").addInterceptors(tokenCheck, camera.sourceCheck())
                .setAllowedOriginPatterns("*");
    }
}
