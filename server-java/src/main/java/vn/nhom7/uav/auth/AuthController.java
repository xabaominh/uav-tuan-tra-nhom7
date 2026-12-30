package vn.nhom7.uav.auth;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.api.ApiException;

@RestController
class AuthController {
    record Login(@NotNull String username, @NotNull String password) {}

    private final Settings settings;
    private final SessionStore sessions;

    AuthController(Settings settings, SessionStore sessions) {
        this.settings = settings;
        this.sessions = sessions;
    }

    @PostMapping("/api/login")
    Map<String, String> login(@Valid @RequestBody Login body) throws InterruptedException {
        // Luôn so cả hai, để thời gian trả lời không cho biết sai ở đâu
        if (!(same(body.username(), settings.adminUser()) & same(body.password(), settings.adminPass()))) {
            Thread.sleep(1000);     // làm chậm việc dò mật khẩu
            throw new ApiException(401, "Sai tên đăng nhập hoặc mật khẩu");
        }
        return Map.of("token", sessions.create(settings.adminUser()), "username", settings.adminUser());
    }

    @PostMapping("/api/logout")
    Map<String, Boolean> logout(@RequestAttribute Session session) {
        sessions.delete(session.token());
        return Map.of("ok", true);
    }

    private static boolean same(String a, String b) {
        return MessageDigest.isEqual(a.getBytes(StandardCharsets.UTF_8), b.getBytes(StandardCharsets.UTF_8));
    }
}
