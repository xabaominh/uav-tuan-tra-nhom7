package vn.nhom7.uav.service;

import java.util.List;
import java.util.Map;
import tools.jackson.databind.JsonNode;
import vn.nhom7.uav.entity.CommandLog;
import vn.nhom7.uav.entity.Session;

/** Mọi thứ gửi xuống UAV: lệnh bay, lộ trình, tình huống giả lập và nhịp máy chủ. */
public interface CommandService {
    /** Trả về mã lệnh. Kết quả thật đến sau qua bản tin ack. */
    String command(String type, Map<String, Double> params, Session session);

    /** Giao một lộ trình đã lưu cho UAV. Trả về mã lệnh. */
    String assignMission(long missionId, Session session);

    /** Tạo tình huống quanh UAV ảo để demo. UAV trên Wokwi thì chỉnh cảm biến ngay trên mạch. */
    void simulate(String action);

    /** Nhật ký lệnh, mới nhất đứng trước. */
    List<CommandLog> log(int limit);

    /** Lộ trình UAV đang giữ từ trước khi máy chủ mở lại. */
    void loadMission();

    /** Báo cho UAV biết máy chủ còn sống, kèm id các cảnh báo đã nhận để nó thôi gửi lại. */
    void sendHeartbeat();

    /** UAV trả lời một lệnh. Phải gọi trong khóa của UavStateService. */
    void onAck(JsonNode ack);

    /** Bỏ lộ trình nếu telemetry cho thấy UAV không còn giữ nó. Phải gọi trong khóa của UavStateService. */
    void forgetLostMission(JsonNode telemetry);
}
