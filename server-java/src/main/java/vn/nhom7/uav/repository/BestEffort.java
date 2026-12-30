package vn.nhom7.uav.repository;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;

public final class BestEffort {
    private static final Logger log = LoggerFactory.getLogger(BestEffort.class);

    private BestEffort() {}

    /** Không ghi được cơ sở dữ liệu thì chỉ mất phần lưu trữ, lệnh và số liệu trực tiếp vẫn phải đi tiếp. */
    public static boolean write(String what, Runnable work) {
        try {
            work.run();
            return true;
        } catch (DataAccessException e) {
            log.warn("Không ghi được {}: {}", what, e.getMostSpecificCause().toString());
            return false;
        }
    }
}
