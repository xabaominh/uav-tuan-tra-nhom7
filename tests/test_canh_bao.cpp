// Kiểm thử việc giữ cảnh báo tới khi máy chủ báo đã nhận, không cần thư viện.
// Biên dịch: g++ -std=gnu++17 tests/test_canh_bao.cpp -o canh_bao
#include <cstdio>
#include <string>
#include "../firmware/flight.h"

static int bad = 0;
static void check(const char* name, bool ok) { printf("%s %s\n", ok ? "ĐẠT  " : "HỎNG ", name); bad += !ok; }

static Flight f({21.0639, 105.7879});
static Event e;
static uint32_t raise() {                  // mỗi lần dừng khẩn cấp là một cảnh báo
  f.state = IDLE;
  f.command("ESTOP");
  return f.eventId;
}
static std::string sendAll() {             // id các cảnh báo được đưa ra gửi, tính từ số đầu tiên
  std::string s;
  while (f.nextEvent(e)) s += std::to_string(e.id - 100) + " ";
  return s;
}

int main() {
  f.eventId = 100;
  raise(); raise();
  check("gửi mỗi cảnh báo một lần, đúng thứ tự", sendAll() == "1 2 " && sendAll() == "");
  f.resendEvents();
  check("nối lại thì gửi lại những gì chưa được báo nhận", sendAll() == "1 2 ");
  f.confirmEvent(101);
  raise();
  check("đã báo nhận thì thôi, cảnh báo mới vẫn được gửi", sendAll() == "3 ");
  f.confirmEvent(999);
  f.resendEvents();
  check("id lạ không làm mất cảnh báo", sendAll() == "2 3 ");
  f.confirmEvent(102); f.confirmEvent(103);

  for (int i = 0; i < 5; i++) raise();
  sendAll();
  for (int i = 0; i < 5; i++) raise();     // mất mạng, thêm 5 cái chưa gửi: chỉ giữ được 8
  check("đầy thì bỏ cái cũ đã gửi, giữ cái chưa gửi", sendAll() == "9 10 11 12 13 ");
  f.resendEvents();
  check("vẫn giữ đủ 8 cảnh báo", sendAll() == "6 7 8 9 10 11 12 13 ");
  return bad > 0;
}
