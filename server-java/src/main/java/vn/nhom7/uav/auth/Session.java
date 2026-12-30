package vn.nhom7.uav.auth;

public record Session(String token, String username, double expires) {}
