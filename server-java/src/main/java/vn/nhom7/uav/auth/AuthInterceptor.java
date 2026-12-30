package vn.nhom7.uav.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import vn.nhom7.uav.api.ApiException;

/** Mọi API trừ đăng nhập đều cần token. Phiên tìm được nằm ở thuộc tính "session" của yêu cầu. */
@Component
public class AuthInterceptor implements HandlerInterceptor, WebMvcConfigurer {
    private final SessionStore sessions;

    public AuthInterceptor(SessionStore sessions) {
        this.sessions = sessions;
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(this).addPathPatterns("/api/**").excludePathPatterns("/api/login");
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        String header = request.getHeader("Authorization");
        String token = header != null && header.startsWith("Bearer ") ? header.substring(7) : header;
        request.setAttribute("session", sessions.find(token).orElseThrow(() -> new ApiException(401, "Cần đăng nhập")));
        return true;
    }
}
