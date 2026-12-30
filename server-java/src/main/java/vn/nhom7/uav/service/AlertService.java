package vn.nhom7.uav.service;

import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import tools.jackson.databind.JsonNode;
import vn.nhom7.uav.entity.Alert;

/** Cảnh báo từ UAV và từ camera. */
public interface AlertService {
    /** Mới nhất đứng trước, kể cả cảnh báo chưa ghi được vào cơ sở dữ liệu. */
    List<Alert> list(int limit);

    /** Đánh dấu đã xử lý. */
    void ack(long id);

    /** Tệp ảnh của cảnh báo, nếu có. */
    Optional<Path> picture(long id);

    /** UAV báo một sự kiện. Phải gọi trong khóa của UavStateService. */
    void onEvent(JsonNode event);

    /** Camera thấy người. Chỉ báo khi UAV đang bay, giống quy tắc của PIR trên firmware. */
    void onCameraPerson(byte[] jpeg);
}
