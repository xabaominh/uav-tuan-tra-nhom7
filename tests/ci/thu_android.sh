#!/usr/bin/env bash
# Cài APK lên máy ảo Android, đăng nhập vào hệ thống đang chạy và chụp màn hình.
set -euo pipefail
apk=$1
mkdir -p anh-ci
# avdmanager và emulator mặc định tìm máy ảo ở hai chỗ khác nhau
export ANDROID_AVD_HOME="$HOME/.android/avd"
mkdir -p "$ANDROID_AVD_HOME"
python chay.py --khong-mo-web > anh-ci/may-chu.log 2>&1 &
sdk=$ANDROID_HOME/cmdline-tools/latest/bin
anh="system-images;android-34;google_apis;x86_64"
{ yes || true; } 2> /dev/null | "$sdk/sdkmanager" --install "$anh" emulator platform-tools > /dev/null
echo no | "$sdk/avdmanager" create avd -n thu -k "$anh" -d pixel_6 --force
"$ANDROID_HOME/emulator/emulator" -avd thu -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -memory 3072 > anh-ci/may-ao.log 2>&1 &
adb=$ANDROID_HOME/platform-tools/adb
timeout 400 "$adb" wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
"$adb" install -r "$apk"
pip install -q playwright
for _ in $(seq 60); do curl -sf http://127.0.0.1:8000 > /dev/null && break; sleep 1; done
python tests/ci/kich_ban.py chuan-bi &
for _ in $(seq 90); do [ -f anh-ci/san-sang.txt ] && break; sleep 1; done

"$adb" shell am start -W -n vn.nhom7.uav_dieu_khien/.MainActivity
sleep 12
chup() { "$adb" exec-out screencap -p > "anh-ci/$1.png"; }
chup dang-nhap
mk=$(sed -n 's/^ADMIN_PASS=//p' server/.env | tr -d '\r')
truoc=$(python tests/ci/kich_ban.py dem-phien)
# Địa chỉ máy chủ đã đúng sẵn cho máy ảo. Chạm vào ô Tài khoản, tọa độ theo màn hình Pixel 6
"$adb" shell input tap 540 1220; sleep 3
"$adb" shell input text admin
"$adb" shell input keyevent TAB
"$adb" shell input text "$mk"
sleep 1; chup dang-nhap-2
"$adb" shell input keyevent ENTER
sleep 6; chup app
sau=$(python tests/ci/kich_ban.py dem-phien)
[ "$sau" -gt "$truoc" ] || { echo "App chưa đăng nhập được"; exit 1; }
python tests/ci/kich_ban.py tinh-huong
for i in 1 2 3 4 5 6 7 8; do sleep 0.7; chup "app-canh-bao-$i"; done
sleep 4
touch anh-ci/dung.txt
"$adb" shell pidof vn.nhom7.uav_dieu_khien
python tests/ci/kich_ban.py kiem-tra
