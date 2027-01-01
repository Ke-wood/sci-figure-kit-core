"""Local graph style library with locked, atomic persistence."""
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile

from graph_style import validate_style


FILENAME = "graph-templates-v1.json"
LOCK_FILENAME = ".graph-templates-v1.lock"
ALLOWED_FINE_KEYS = frozenset((
    "colors",
    "symbols",
    "width",
    "cap",
    "line",
    "ink",
    "opacity",
    "publication","press",
))
_MISSING = object()


def _has_chinese(message):
    return any("\u4e00" <= char <= "\u9fff" for char in message)


def _validate_name(name, label="样式名称"):
    if not isinstance(name, str) or not name.strip() or not name.isprintable():
        raise ValueError(f"{label}必须是非空可打印字符串")


def _call_validator(style):
    try:
        validate_style(style)
    except ValueError as exc:
        message = str(exc)
        if not _has_chinese(message):
            message = "样式不符合 graph_style.validate_style 标准"
        raise ValueError(message) from None
    except (KeyError, RecursionError, TypeError):
        raise ValueError("样式不符合 graph_style.validate_style 标准") from None


def _validate_style(style):
    if not isinstance(style, dict):
        raise ValueError("样式必须是字典")
    fine = style.get("fine", _MISSING)
    if fine is not _MISSING and not isinstance(fine, dict):
        raise ValueError("fine 必须是字典")
    if isinstance(fine, dict):
        forbidden = set(fine) - ALLOWED_FINE_KEYS
        if forbidden:
            raise ValueError(
                "fine 仅允许 colors、symbols、width、cap、line、ink、opacity、publication、press"
            )
    if style.get("title") != "":
        raise ValueError("样式标题必须为空")

    _call_validator(style)


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"invalid constant {value}")


def _decode(raw,validator=_validate_style):
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except (RecursionError, UnicodeError, ValueError):
        raise ValueError("样式库文件损坏，无法解析") from None
    if not isinstance(data, dict):
        raise ValueError("样式库文件结构无效")
    for name, style in data.items():
        try:
            _validate_name(name, "样式库中的名称")
            validator(style)
        except ValueError as exc:
            raise ValueError(f"样式库文件内容无效：{exc}") from None
    return data


def _encode(data):
    try:
        return json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ).encode("utf-8")
    except (OverflowError, RecursionError, TypeError, ValueError):
        raise ValueError("样式库数据包含无法保存的值") from None


class StyleLibrary:
    """Persistent mapping of style names to validated graph style dictionaries."""

    validator = staticmethod(_validate_style)

    def __init__(self, directory):
        try:
            self.directory = Path(directory)
        except TypeError:
            raise ValueError("样式库目录无效") from None
        self.path = self.directory / FILENAME
        self.lock_path = self.directory / LOCK_FILENAME

    def _ensure_directory(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise OSError("无法创建样式库目录") from None
        if not self.directory.is_dir():
            raise OSError("样式库目录无效")

    def _load(self):
        try:
            exists = self.directory.exists()
            is_directory = self.directory.is_dir() if exists else False
        except OSError:
            raise OSError("无法检查样式库目录") from None
        if not exists:
            return {}
        if not is_directory:
            raise OSError("样式库目录无效")
        try:
            if self.path.is_symlink():
                raise ValueError("样式库文件不能是符号链接")
            exists = self.path.exists()
            is_file = self.path.is_file() if exists else False
            if not exists:
                return {}
            if not is_file:
                raise ValueError("样式库路径不是普通文件")
            raw = self.path.read_bytes()
        except ValueError:
            raise
        except OSError:
            raise OSError("无法读取样式库文件") from None
        return _decode(raw,self.validator)

    def _lock(self):
        self._ensure_directory()
        lock = QLockFile(str(self.lock_path))
        if not lock.tryLock(0):
            raise OSError("样式库正被其他窗口写入或目录不可写，请稍后重试")
        return lock

    def _write(self, data):
        if self.path.is_symlink():
            raise ValueError("样式库文件不能是符号链接")
        raw = _encode(data)
        output = QSaveFile(str(self.path))
        output.setDirectWriteFallback(False)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError("无法创建样式库临时文件")
        if output.write(raw) != len(raw):
            output.cancelWriting()
            raise OSError("写入样式库文件不完整")
        if not output.commit():
            output.cancelWriting()
            raise OSError("无法原子保存样式库文件")

    def list_all(self):
        return self._load()

    def save(self, name, style):
        _validate_name(name)
        self.validator(style)
        lock = self._lock()
        try:
            data = self._load()
            if name in data:
                raise ValueError("同名样式已存在，禁止覆盖")
            data[name] = style
            self._write(data)
        finally:
            lock.unlock()

    def rename(self, old, new):
        _validate_name(old, "原样式名称")
        _validate_name(new, "新样式名称")
        lock = self._lock()
        try:
            data = self._load()
            if old not in data:
                raise ValueError("要重命名的样式不存在")
            if new in data:
                raise ValueError("新名称已存在，禁止覆盖")
            renamed = {}
            for name, style in data.items():
                renamed[new if name == old else name] = style
            self._write(renamed)
        finally:
            lock.unlock()

    def remove(self, name):
        _validate_name(name)
        lock = self._lock()
        try:
            data = self._load()
            if name not in data:
                raise ValueError("要删除的样式不存在")
            del data[name]
            self._write(data)
        finally:
            lock.unlock()
