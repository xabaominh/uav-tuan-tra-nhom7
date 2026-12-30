"""Nối chương trình sim (logic firmware thật) với MQTT, thay cho Wokwi khi kiểm thử.
Dùng: python fake_wokwi.py <sim> <host> <port> <uav_id>. Gửi JSON cảm biến vào uav/<id>/test để đổi cảm biến."""
import json
import queue
import subprocess
import sys
import time

import paho.mqtt.client as mqtt

sim, host, port, uid = sys.argv[1:]
proc = subprocess.Popen([sim], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
inbox = queue.Queue()
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
base = f"uav/{uid}/"
c.will_set(base + "status", '{"online":false}', 1, True)
c.on_message = lambda _c, _u, m: inbox.put((m.topic.rsplit("/", 1)[-1], json.loads(m.payload)))


def on_connect(c, *_):
    c.subscribe([(base + t, 1) for t in ("command", "mission", "test")])
    c.publish(base + "status", '{"online":true}', 1, True)


c.on_connect = on_connect
c.connect(host, int(port), 5)
c.loop_start()


def step(obj, publish_telemetry=True):
    proc.stdin.write(json.dumps(obj) + "\n")
    proc.stdin.flush()
    while (line := proc.stdout.readline().strip()) != ".":
        kind, body = line.split(" ", 1)
        if kind != "telemetry" or publish_telemetry:
            c.publish(base + kind, body)


n = 0
while True:
    while not inbox.empty():
        tail, data = inbox.get()
        step({"in": data} if tail == "test" else {"topic": tail, "data": data})
    step({"tick": 0.1}, n % 10 == 0)
    n += 1
    time.sleep(0.1)
