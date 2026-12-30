// Chạy đúng logic firmware trên máy tính. Mỗi dòng vào là JSON:
//   {"in":{...}} đổi cảm biến | {"topic":"command","data":{...}} | {"tick":giây}
#include <iostream>
#include <string>
#include "../firmware/protocol.h"
int main() {
  Flight f({21.0639, 105.7879});
  Inputs in;
  char buf[1024];
  std::string line;
  while (std::getline(std::cin, line)) {
    JsonDocument d;
    if (deserializeJson(d, line)) continue;
    if (d["in"].is<JsonObject>()) {
      JsonObject i = d["in"];
      in.battery = i["battery"] | in.battery;
      in.distance = i["distance"] | in.distance;
      in.tilt = i["tilt"] | in.tilt;
      in.motion = i["motion"] | in.motion;
      in.estop = i["estop"] | in.estop;
      in.link = i["link"] | in.link;
    } else if (d["topic"].is<const char*>()) {
      std::string data;
      serializeJson(d["data"], data);
      if (handleMessage(f, d["topic"], (const uint8_t*)data.data(), data.size(), buf, sizeof buf))
        std::cout << "ack " << buf << "\n";
    } else {
      for (float t = d["tick"] | 0.1f; t > 1e-4f; t -= 0.1f) f.update(in, 0.1f);
      Event e;
      while (f.popEvent(e)) { writeEvent(e, buf, sizeof buf); std::cout << "event " << buf << "\n"; }
      writeTelemetry(f, 0, buf, sizeof buf);
      std::cout << "telemetry " << buf << "\n";
    }
    std::cout << "." << std::endl;
  }
}
