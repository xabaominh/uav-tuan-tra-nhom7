package vn.nhom7.uav.controller;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.util.Map;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import vn.nhom7.uav.entity.Session;
import vn.nhom7.uav.service.AuthService;

@RestController
class AuthController {
    record Login(@NotNull String username, @NotNull String password) {}

    private final AuthService auth;

    AuthController(AuthService auth) {
        this.auth = auth;
    }

    @PostMapping("/api/login")
    Map<String, String> login(@Valid @RequestBody Login body) {
        return Map.of("token", auth.login(body.username(), body.password()), "username", body.username());
    }

    @PostMapping("/api/logout")
    Map<String, Boolean> logout(@RequestAttribute Session session) {
        auth.logout(session.token());
        return Map.of("ok", true);
    }
}
