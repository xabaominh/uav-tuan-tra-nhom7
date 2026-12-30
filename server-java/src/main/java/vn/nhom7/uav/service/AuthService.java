package vn.nhom7.uav.service;

import java.util.Optional;
import vn.nhom7.uav.entity.Session;

public interface AuthService {
    /** Trả về token của phiên mới. Sai thì chậm lại rồi báo lỗi 401. */
    String login(String username, String password);

    /** Phiên còn hạn của token này. */
    Optional<Session> find(String token);

    void logout(String token);

    /** Đổi ADMIN_PASS rồi mở lại máy chủ thì phiên đăng nhập bằng mật khẩu cũ phải hết hiệu lực. */
    void endSessionsOfOldPassword();
}
