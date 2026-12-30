"""One JSON request over the native Qt local transport, with no TCP listener."""
import os
import re
import sys
from time import monotonic
from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalSocket


def exchange(code,raw):
    if not re.fullmatch("[a-f0-9]{32}",code):
        raise ValueError("无效连接码")
    if len(raw)>262143 or b"\n" in raw:
        raise ValueError("请求过大或格式错误")
    socket = QLocalSocket()
    socket.connectToServer("sfk-"+code)
    if not socket.waitForConnected(2500):
        raise ConnectionError("工作台未开启连接或连接码已失效")
    socket.write(raw+b"\n")
    end = monotonic()+8
    while socket.bytesToWrite():
        if not socket.waitForBytesWritten(2500):
            raise ConnectionError("写入超时")
    while not socket.canReadLine():
        if monotonic()>end or socket.bytesAvailable()>2**20 or not socket.waitForReadyRead(8000):
            if socket.canReadLine():
                break
            raise ConnectionError("工作台未响应，请重新读取状态后再操作")
    return bytes(socket.readLine())


if __name__=="__main__":
    import json
    app = QCoreApplication([])
    try:
        sys.stdout.buffer.write(exchange(os.environ.get("SFK_SESSION",""),sys.stdin.buffer.read()))
    except Exception as exc:
        print(json.dumps({"error":str(exc)}))
