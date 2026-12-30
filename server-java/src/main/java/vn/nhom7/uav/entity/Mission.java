package vn.nhom7.uav.entity;

import java.util.List;

/** Lộ trình tuần tra. Trong bảng missions, points là chuỗi JSON. */
public record Mission(long id, String name, double alt, List<Point> points, double created) {}
