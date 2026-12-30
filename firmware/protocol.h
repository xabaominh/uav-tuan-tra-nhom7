// Đọc và ghi các bản tin JSON trao đổi qua MQTT.
#pragma once
#include <ArduinoJson.h>
#include "uav.h"

// Nhịp của máy chủ là danh sách id các cảnh báo nó vừa nhận được, ví dụ [12,13]
inline void handleHeartbeat(Flight& f, const uint8_t* data, size_t len) {
  JsonDocument doc;
  if (deserializeJson(doc, data, len)) return;
  for (JsonVariant id : doc.as<JsonArray>()) f.confirmEvent(id.as<uint32_t>());
}

// Xử lý một bản tin tới, `now` là millis(). Trả về độ dài bản tin ack đã ghi vào `ack`, 0 nếu không cần trả lời.
inline size_t handleMessage(Flight& f, const char* topicTail, const uint8_t* data, size_t len, uint32_t now,
                            char* ack, size_t cap) {
  JsonDocument doc;
  const char* error = nullptr;
  if (deserializeJson(doc, data, len)) return 0;

  // Lệnh kẹt trong mạng rồi mới tới thì bỏ, trừ dừng khẩn cấp: thà dừng muộn còn hơn không dừng
  const char* type = doc["type"] | "";
  if (doc["at"].is<uint32_t>() && tooLate(doc["at"].as<uint32_t>(), now) && strcmp(type, "ESTOP")) {
    error = "Lệnh tới quá muộn nên UAV bỏ qua, hãy gửi lại";
  } else if (!strcmp(topicTail, "command")) {
    if (!strcmp(type, "MANUAL")) {
      JsonObject p = doc["params"];
      error = f.manualMove(p["forward"] | 0.0f, p["right"] | 0.0f, p["up"] | 0.0f, p["yaw"] | 0.0f);
    } else {
      error = f.command(type);
    }
  } else if (!strcmp(topicTail, "mission")) {
    LatLon pts[MAX_WP];
    JsonArray list = doc["points"].as<JsonArray>();
    int n = 0;
    for (JsonObject p : list) {
      if (n < MAX_WP) pts[n] = {p["lat"] | 0.0, p["lon"] | 0.0};
      n++;
    }
    error = f.setMission(pts, n, doc["alt"] | DEFAULT_ALT);
  } else {
    return 0;
  }

  JsonDocument out;
  out["cmd_id"] = doc["cmd_id"];
  out["ok"] = error == nullptr;
  if (error) out["reason"] = error;
  return serializeJson(out, ack, cap);
}

inline size_t writeTelemetry(const Flight& f, float baroAlt, uint32_t now, char* buf, size_t cap) {
  JsonDocument d;
  LatLon p = f.pos();
  d["state"] = stateName(f.state);
  d["lat"] = p.lat;
  d["lon"] = p.lon;
  d["alt"] = roundf(f.alt * 10) / 10;
  d["baroAlt"] = roundf(baroAlt * 10) / 10;
  d["heading"] = (int)roundf(f.heading) % 360;
  d["speed"] = roundf(f.speed * 10) / 10;
  d["pitch"] = roundf(f.in.pitch * 10) / 10;
  d["roll"] = roundf(f.in.roll * 10) / 10;
  d["battery"] = roundf(f.in.battery);
  d["distance"] = roundf(f.in.distance);
  d["gps"] = f.in.gps;
  d["sats"] = f.in.sats;
  d["motion"] = f.in.motion;
  d["wp"] = f.wp;
  d["wpCount"] = f.wpCount;
  d["ms"] = now;                 // máy chủ dựa vào đây để ghi giờ gửi vào lệnh
  return serializeJson(d, buf, cap);
}

inline size_t writeEvent(const Event& e, char* buf, size_t cap) {
  JsonDocument d;
  d["id"] = e.id;
  d["kind"] = e.kind;
  d["level"] = e.level;
  d["message"] = e.message;
  d["lat"] = e.pos.lat;
  d["lon"] = e.pos.lon;
  return serializeJson(d, buf, cap);
}
