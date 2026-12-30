package vn.nhom7.uav.service;

import java.util.List;
import vn.nhom7.uav.entity.Mission;
import vn.nhom7.uav.entity.Point;

/** Các lộ trình đã lưu. */
public interface MissionService {
    /** Mới nhất đứng trước. */
    List<Mission> list();

    /** Trả về số thứ tự của lộ trình mới. */
    long create(String name, double alt, List<Point> points);

    void delete(long id);
}
