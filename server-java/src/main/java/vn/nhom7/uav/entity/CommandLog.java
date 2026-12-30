package vn.nhom7.uav.entity;

/** Một dòng nhật ký lệnh. ok trống là UAV chưa trả lời, 1 là đã nhận, 0 là từ chối kèm reason. */
public record CommandLog(String id, String uav, Double ts, String username, String type, Integer ok, String reason) {}
