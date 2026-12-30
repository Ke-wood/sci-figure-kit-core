"""Local P2 projects. Cooperating writers lock across revision check and replacement."""
import hashlib
import json
import sys
import time
from pathlib import Path
from uuid import UUID, uuid4

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile
from linked import validate_links

NAME = "figure-studio.json"
MAX_BYTES = 64 * 1024 * 1024


class Conflict(Exception):
    pass


def validate(data):
    if isinstance(data, dict) and "objects" in data:
        return validate_links(data)
    if (not isinstance(data, dict) or set(data) != {"rows","draft","error","points"}
            or data["error"] not in ("SD","SEM") or type(data["points"]) is not bool
            or not isinstance(data["draft"], str) or not isinstance(data["rows"], list)
            or not 1 <= len(data["rows"]) <= 5000):
        raise ValueError("无效的 P2 数据表或项目设置")
    for row in data["rows"]:
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(v,str) for v in row):
            raise ValueError("P2 表格需要组名与观测值两列")


def load_snapshot(file):
    if file.is_symlink() or file.stat().st_size > MAX_BYTES:
        raise ValueError("项目链接或文件大小不受支持")
    raw = file.read_bytes()
    try:
        obj = json.loads(raw.decode("utf-8"))
        if (not isinstance(obj,dict) or set(obj) != {"format","id","version","data"}
                or obj["format"] not in ("figure-studio/1","figure-studio/2")):
            raise ValueError("项目格式不匹配")
        for key in ("id","version"):
            UUID(str(obj[key]))
        validate(obj["data"])
        if ("objects" in obj["data"]) != (obj["format"] == "figure-studio/2"):
            raise ValueError("项目格式与数据不匹配")
    except (KeyError, RecursionError, ValueError) as exc:
        raise ValueError("无法读取 P2 项目，请检查原件或历史版本") from exc
    return obj, hashlib.sha256(raw).hexdigest(), raw


def read_project(folder):
    obj, revision, _ = load_snapshot(Path(folder)/NAME)
    return obj["data"], revision


def atomic(path, raw, previous=None):
    # Windows readers can briefly block replacement. Keep the project lock
    # and verify the original bytes before every fresh QSaveFile attempt.
    for delay in (0, .025, .05, .1):
        if delay:
            time.sleep(delay)
            if (path.is_symlink() or path.exists() != (previous is not None)
                    or (previous is not None and (path.stat().st_size != len(previous)
                                                 or path.read_bytes() != previous))):
                raise Conflict("保存期间磁盘文件已变化，已停止写入")
        out = QSaveFile(str(path))
        if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(raw) != len(raw):
            raise OSError(out.errorString())
        if out.commit():
            return
        if sys.platform != "win32":
            break
    raise OSError(out.errorString())


def write_project(folder, data, expected):
    validate(data)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / NAME
    lock = QLockFile(str(folder/".figure-studio.lock"))
    if not lock.tryLock(0):
        raise Conflict("项目正被写入或目录不可写，请重试或另存副本")
    try:
        uid = str(uuid4())
        if file.exists():
            obj, revision, previous = load_snapshot(file)
            if revision != expected:
                raise Conflict("磁盘版本已变化，请另存副本或重新打开。当前修改已保留。")
            uid = obj["id"]
            history = folder/"history"
            history.mkdir(exist_ok=True)
            if history.resolve() != folder.resolve()/"history":
                raise ValueError("历史目录不可重定向")
            snapshot = history/(revision+".json")
            if snapshot.is_symlink() or (snapshot.exists() and snapshot.read_bytes() != previous):
                raise Conflict("历史文件已变化，停止写入")
            if not snapshot.exists():
                atomic(snapshot, previous)
        elif expected is not None or file.is_symlink():
            raise Conflict("原项目已移走，请另存副本")
        elif (folder/"project.json").exists():
            raise Conflict("此目录含旧工作台项目，请选择新目录")
        fmt = "figure-studio/2" if "objects" in data else "figure-studio/1"
        payload = dict(format=fmt, id=uid, version=str(uuid4()), data=data)
        raw = json.dumps(payload,ensure_ascii=False,indent=2).encode("utf-8")
        if len(raw) > MAX_BYTES:
            raise ValueError("项目超过 64 MiB 上限，请拆分项目")
        atomic(file,raw,previous if expected is not None else None)
        return hashlib.sha256(raw).hexdigest()
    finally:
        lock.unlock()
