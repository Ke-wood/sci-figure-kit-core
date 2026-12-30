"""Explicit local Figure Studio session API for external assistants."""
import json
import os
import subprocess
from time import monotonic,sleep

from . import CORE
from .adapter import qt_python


def live(request=None,session=None):
    code = session or os.environ.get("SFK_SESSION")
    if not code:
        raise ValueError("请在工作台 AI 助手开启连接，设置 SFK_SESSION")
    raw = json.dumps({"action":"state"} if request is None else request,ensure_ascii=False,allow_nan=False).encode()
    run = subprocess.run([str(qt_python()),"-I","-X","utf8",str(CORE/"desktop/live_client.py")],
        env=dict(os.environ,SFK_SESSION=code),input=raw,capture_output=True,timeout=15)
    if run.returncode:
        raise RuntimeError(run.stderr.decode("utf8","replace")[-450:])
    reply = json.loads(run.stdout)
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply


def watch(session=None,seconds=60,interval=.5):
    """Yield changed state only. Stop automatically on disconnection."""
    until = monotonic()+seconds
    prior = None
    while monotonic()<until:
        state = live(session=session)
        if state!=prior:
            prior = state
            yield state
        sleep(max(.25,interval))
