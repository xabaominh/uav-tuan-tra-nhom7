package vn.nhom7.uav;

import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.stereotype.Component;
import vn.nhom7.uav.auth.PasswordMark;

/** Các việc phải xong trước khi cổng web mở, theo đúng thứ tự. */
@Component
class Startup implements SmartInitializingSingleton {
    private final PasswordMark passwordMark;

    Startup(PasswordMark passwordMark) {
        this.passwordMark = passwordMark;
    }

    @Override
    public void afterSingletonsInstantiated() {
        passwordMark.endSessionsOfOldPassword();
    }
}
