package vn.nhom7.uav.service.impl;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Clock;
import java.util.Arrays;
import java.util.Base64;
import java.util.Optional;
import org.bouncycastle.crypto.generators.SCrypt;
import org.springframework.stereotype.Service;
import vn.nhom7.uav.Settings;
import vn.nhom7.uav.Times;
import vn.nhom7.uav.entity.PasswordMark;
import vn.nhom7.uav.entity.Session;
import vn.nhom7.uav.exception.ApiException;
import vn.nhom7.uav.repository.PasswordMarkRepository;
import vn.nhom7.uav.repository.SessionRepository;
import vn.nhom7.uav.service.AuthService;

@Service
public class AuthServiceImpl implements AuthService {
    private static final int SESSION_SECONDS = 7 * 86400;

    private final SecureRandom random = new SecureRandom();
    private final Settings settings;
    private final SessionRepository sessions;
    private final PasswordMarkRepository passwordMarks;
    private final Clock clock;

    public AuthServiceImpl(Settings settings, SessionRepository sessions, PasswordMarkRepository passwordMarks, Clock clock) {
        this.settings = settings;
        this.sessions = sessions;
        this.passwordMarks = passwordMarks;
        this.clock = clock;
    }

    @Override
    public String login(String username, String password) {
        // Luôn so cả hai, để thời gian trả lời không cho biết sai ở đâu
        if (!(same(username, settings.adminUser()) & same(password, settings.adminPass()))) {
            slowDown();
            throw new ApiException(401, "Sai tên đăng nhập hoặc mật khẩu");
        }
        byte[] bytes = new byte[32];
        random.nextBytes(bytes);
        String token = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
        double now = Times.now(clock);
        sessions.deleteExpired(now);
        sessions.insert(new Session(token, settings.adminUser(), now + SESSION_SECONDS));
        return token;
    }

    private static boolean same(String a, String b) {
        return MessageDigest.isEqual(a.getBytes(StandardCharsets.UTF_8), b.getBytes(StandardCharsets.UTF_8));
    }

    /** Làm chậm việc dò mật khẩu. */
    private static void slowDown() {
        try {
            Thread.sleep(1000);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    @Override
    public Optional<Session> find(String token) {
        return sessions.findValid(token == null ? "" : token, Times.now(clock));
    }

    @Override
    public void logout(String token) {
        sessions.deleteByToken(token);
    }

    static byte[] mark(String password, byte[] salt) {
        return SCrypt.generate(password.getBytes(StandardCharsets.UTF_8), salt, 1 << 14, 8, 1, 64);
    }

    @Override
    public void endSessionsOfOldPassword() {
        PasswordMark saved = passwordMarks.find().orElse(null);
        byte[] salt = saved != null ? saved.salt() : SecureRandom.getSeed(16);
        byte[] mark = mark(settings.adminPass(), salt);
        if (saved == null || !Arrays.equals(saved.mark(), mark)) {
            sessions.deleteAll();
            passwordMarks.save(new PasswordMark(salt, mark));
        }
    }
}
