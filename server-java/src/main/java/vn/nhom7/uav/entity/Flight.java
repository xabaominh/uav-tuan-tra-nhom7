package vn.nhom7.uav.entity;

import com.fasterxml.jackson.annotation.JsonProperty;

/** Một chuyến bay, từ lúc cất cánh tới lúc về IDLE. Ba trường cuối tính từ các mẫu telemetry của chuyến đó. */
public record Flight(long id, String uav, Double started, Double ended, @JsonProperty("max_alt") Double maxAlt,
                     @JsonProperty("min_battery") Double minBattery, long samples) {}
