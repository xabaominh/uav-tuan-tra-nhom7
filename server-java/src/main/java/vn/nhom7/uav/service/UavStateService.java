package vn.nhom7.uav.service;

import java.util.function.Supplier;
import tools.jackson.databind.node.ObjectNode;

/** Trạng thái đang chạy của UAV, giữ trong bộ nhớ. */
public interface UavStateService {
    /**
     * Mọi lần đọc và đổi trạng thái đều nằm trong khóa này.
     * Trong khóa được ghi cơ sở dữ liệu và xếp tin cho các trang. Không được gửi WebSocket, chạy mô hình hay ngủ,
     * vì lệnh dừng khẩn cấp cũng phải chờ khóa này.
     */
    <T> T locked(Supplier<T> work);

    boolean online();

    /** Chuyến bay đang ghi, null nếu UAV không bay. */
    Long flightId();

    /** Trạng thái cho GET /api/uavs/{id}/state. */
    ObjectNode view();
}
