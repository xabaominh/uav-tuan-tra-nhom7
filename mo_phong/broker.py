"""Broker MQTT nhỏ chạy ngay trên máy, chỉ nhận kết nối từ chính máy này. Dùng: python broker.py <port>"""
import asyncio
import logging
import sys

from amqtt.broker import Broker


async def main():
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{sys.argv[1]}"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
    })
    await broker.start()
    await asyncio.Event().wait()


logging.disable(logging.ERROR)       # chay.py dò cổng khiến thư viện cảnh báo thừa
asyncio.run(main())
