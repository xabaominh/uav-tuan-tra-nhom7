// Đọc và ghi các bản tin JSON trao đổi qua MQTT.
#pragma once
#include <ArduinoJson.h>
#include "uav.h"

// Xử lý một bản tin tới. Trả về độ dài bản tin ack đã ghi vào `ack`, 0 nếu không cần trả lời.
inline size_t handleMessage(Flight& f, const char* topicTail, const uint8_t* data, size_t len,
                            char* ack, size_t cap) {
  JsonDocument doc;
  const char* error = nullptr;
  if (deserializeJson(doc, data, len)) return 0;

  if (!strcmp(topicTail, "command")) {
    const char* type = doc["type"] | "";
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

inline size_t writeTelemetry(const Flight& f, float baroAlt, char* buf, size_t cap) {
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
  return serializeJson(d, buf, cap);
}

inline size_t writeEvent(const Event& e, char* buf, size_t cap) {
  JsonDocument d;
  d["kind"] = e.kind;
  d["level"] = e.level;
  d["message"] = e.message;
  d["lat"] = e.pos.lat;
  d["lon"] = e.pos.lon;
  return serializeJson(d, buf, cap);
}
