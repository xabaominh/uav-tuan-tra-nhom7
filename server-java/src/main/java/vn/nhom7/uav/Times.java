package vn.nhom7.uav;

import java.time.Clock;

public final class Times {
    private Times() {}

    /** Giây Unix, dùng cho mọi giờ được lưu hay gửi đi. */
    public static double now(Clock clock) {
        return clock.millis() / 1000.0;
    }
}
