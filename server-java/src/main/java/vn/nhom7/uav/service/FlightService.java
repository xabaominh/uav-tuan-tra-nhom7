package vn.nhom7.uav.service;

import java.util.List;
import tools.jackson.databind.node.ObjectNode;
import vn.nhom7.uav.entity.Flight;
import vn.nhom7.uav.entity.Telemetry;

/** Lịch sử bay. Mỗi lần cất cánh tới lúc về IDLE là một chuyến bay. */
public interface FlightService {
    /** 100 chuyến gần nhất, mới nhất đứng trước. */
    List<Flight> list();

    /** Các mẫu của một chuyến bay, theo thứ tự thời gian. */
    List<Telemetry> track(long flightId);

    /** Chuyến bay còn dở từ lần chạy trước: mới đây thì nối tiếp, cũ thì đóng lại. */
    void resume();

    /** Ghi một mẫu telemetry. Phải gọi trong khóa của UavStateService. */
    void record(ObjectNode telemetry);
}
