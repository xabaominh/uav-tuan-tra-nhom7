package vn.nhom7.uav.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;

/** Một mẫu số liệu trong chuyến bay. UAV không gửi trường nào thì ô đó trống. */
public record Telemetry(@JsonIgnore long flightId, Double ts, Double lat, Double lon, Double alt, Double speed,
                        Double battery, Double distance, String state) {}
