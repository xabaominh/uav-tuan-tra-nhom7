package vn.nhom7.uav.entity;

/** Dấu của ADMIN_PASS lần mở máy chủ trước, để biết mật khẩu đã đổi hay chưa. */
public record PasswordMark(byte[] salt, byte[] mark) {}
