"""Metadata, pure filtering, and safe single-shape JSON transfer."""

from collections.abc import Mapping
from copy import deepcopy
import json
import math
from pathlib import Path

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile

from shape_library import check as check_shape


FILENAME = "native-shape-catalog-v1.json"
LOCK_FILENAME = ".native-shape-catalog-v1.lock"
FORMAT = "figure-studio/shape/1"
MAX_BYTES = 1024 * 1024
MAX_CATALOG_BYTES = 4 * 1024 * 1024
MAX_CATEGORY_LENGTH = 80
MAX_JSON_DEPTH = 64
_MISSING = object()
_EXPORT_FIELDS = frozenset(("format", "name", "metadata", "shape"))
_METADATA_FIELDS = frozenset(("category", "favorite"))


def _has_chinese(message):
    return any("\u4e00" <= char <= "\u9fff" for char in message)


def _validate_name(name, label="图型名称"):
    if not isinstance(name, str) or not name.strip() or not name.isprintable():
        raise ValueError(f"{label}必须是非空可打印字符串")
    return name


def _normalize_category(category):
    if not isinstance(category, str):
        raise ValueError("图型分类必须是字符串")
    category = category.strip()
    if len(category) > MAX_CATEGORY_LENGTH or not category.isprintable():
        raise ValueError("图型分类须为不超过 80 个字符的可打印文本")
    return category


def _validate_favorite(favorite):
    if type(favorite) is not bool:
        raise ValueError("收藏标记必须是布尔值")
    return favorite


def _normalize_record(record):
    if not isinstance(record, Mapping):
        raise ValueError("图型元数据必须是字典")
    try:
        keys = set(record)
    except TypeError:
        raise ValueError("图型元数据字段无效") from None
    if keys != _METADATA_FIELDS:
        raise ValueError("图型元数据必须包含且仅包含 category、favorite")
    return {
        "category": _normalize_category(record["category"]),
        "favorite": _validate_favorite(record["favorite"]),
    }


def _normalize_metadata(metadata):
    if not isinstance(metadata, Mapping):
        raise ValueError("图型目录元数据必须是字典")
    result = {}
    for name, record in metadata.items():
        _validate_name(name, "图型目录中的模板名称")
        result[name] = _normalize_record(record)
    return result


def metadata_for(metadata, name):
    """Return an independent, normalized metadata record for one template."""
    _validate_name(name)
    if not isinstance(metadata, Mapping):
        raise ValueError("图型目录元数据必须是字典")
    if name not in metadata:
        return {"category": "", "favorite": False}
    return _normalize_record(metadata[name])


def set_category(metadata, name, category):
    """Return a new catalog with one template's category replaced."""
    _validate_name(name)
    normalized_category = _normalize_category(category)
    result = _normalize_metadata(metadata)
    record = result.setdefault(
        name,
        {"category": "", "favorite": False},
    )
    record["category"] = normalized_category
    return result


def set_favorite(metadata, name, favorite=True):
    """Return a new catalog with one template's favorite flag replaced."""
    _validate_name(name)
    normalized_favorite = _validate_favorite(favorite)
    result = _normalize_metadata(metadata)
    record = result.setdefault(
        name,
        {"category": "", "favorite": False},
    )
    record["favorite"] = normalized_favorite
    return result


def toggle_favorite(metadata, name):
    """Return a new catalog with one template's favorite flag toggled."""
    _validate_name(name)
    result = _normalize_metadata(metadata)
    record = result.setdefault(
        name,
        {"category": "", "favorite": False},
    )
    record["favorite"] = not record["favorite"]
    return result


def filter_shapes(
    names,
    metadata,
    query="",
    *,
    category=None,
    favorite=None,
    favorites_only=False,
):
    """Filter template names without mutating inputs or reading template files."""
    if isinstance(names, (str, bytes)):
        raise ValueError("待筛选的图型名称必须是可迭代集合")
    try:
        candidates = list(names)
    except TypeError:
        raise ValueError("待筛选的图型名称必须是可迭代集合") from None
    if not isinstance(query, str):
        raise ValueError("搜索文本必须是字符串")
    if type(favorites_only) is not bool:
        raise ValueError("favorites_only 必须是布尔值")
    if favorite is not None:
        _validate_favorite(favorite)
    if favorites_only and favorite is False:
        raise ValueError("favorites_only 与 favorite=False 冲突")
    category_filter = (
        None if category is None else _normalize_category(category)
    )
    wanted_favorite = True if favorites_only else favorite
    tokens = query.casefold().split()
    catalog = _normalize_metadata(metadata)
    result = []
    for name in candidates:
        _validate_name(name)
        record = catalog.get(
            name,
            {"category": "", "favorite": False},
        )
        if (
            category_filter is not None
            and record["category"].casefold() != category_filter.casefold()
        ):
            continue
        if (
            wanted_favorite is not None
            and record["favorite"] != wanted_favorite
        ):
            continue
        searchable = (name + "\n" + record["category"]).casefold()
        if all(token in searchable for token in tokens):
            result.append(name)
    return result


def search_shapes(
    names,
    metadata,
    query="",
    *,
    category=None,
    favorite=None,
    favorites_only=False,
):
    """Search and filter template names with the same rules as filter_shapes."""
    return filter_shapes(
        names,
        metadata,
        query,
        category=category,
        favorite=favorite,
        favorites_only=favorites_only,
    )


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


class _NonFiniteNumber(ValueError):
    pass


def _reject_constant(value):
    raise _NonFiniteNumber(value)


def _assert_json_value(value, label):
    active = set()

    def walk(item, depth):
        kind = type(item)
        if item is None or kind in (str, int, bool):
            return
        if kind is float:
            if not math.isfinite(item):
                raise ValueError(f"{label}不能包含非有限数")
            return
        if kind not in (dict, list):
            raise ValueError(f"{label}只允许 JSON 数据")
        if depth > MAX_JSON_DEPTH:
            raise ValueError(f"{label}嵌套层级过深")
        identity = id(item)
        if identity in active:
            raise ValueError(f"{label}不能包含循环引用")
        active.add(identity)
        try:
            if kind is dict:
                for key, child in item.items():
                    if type(key) is not str:
                        raise ValueError(f"{label}的键必须是字符串")
                    walk(child, depth + 1)
            else:
                for child in item:
                    walk(child, depth + 1)
        finally:
            active.remove(identity)

    walk(value, 0)


def _decode_json(raw, label, limit):
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError(f"{label}内容无效")
    if len(raw) > limit:
        raise ValueError(f"{label}超过 {limit} 字节上限")
    try:
        text = bytes(raw).decode("utf-8")
    except UnicodeError:
        raise ValueError(f"{label}损坏或不是有效 JSON") from None
    try:
        data = json.loads(
            text,
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except _NonFiniteNumber:
        raise ValueError(f"{label}不能包含非有限数") from None
    except (RecursionError, TypeError, ValueError):
        raise ValueError(f"{label}损坏或不是有效 JSON") from None
    _assert_json_value(data, label)
    return data


def _encode_json(data, label, limit):
    _assert_json_value(data, label)
    try:
        raw = json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ).encode("utf-8")
    except (OverflowError, RecursionError, TypeError, ValueError):
        raise ValueError(f"{label}包含无法保存的值") from None
    if len(raw) > limit:
        raise ValueError(f"{label}超过 {limit} 字节上限")
    return raw


def _shape_path(path, label):
    try:
        return Path(path)
    except TypeError:
        raise ValueError(f"{label}路径无效") from None


def _read_limited(path, label, limit):
    try:
        if path.is_symlink():
            raise ValueError(f"{label}不能是符号链接")
        if not path.exists():
            raise ValueError(f"{label}不存在")
        if not path.is_file():
            raise ValueError(f"{label}不是普通文件")
        if path.stat().st_size > limit:
            raise ValueError(f"{label}超过 {limit} 字节上限")
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
    except ValueError:
        raise
    except OSError:
        raise OSError(f"无法读取{label}") from None
    if len(raw) > limit:
        raise ValueError(f"{label}超过 {limit} 字节上限")
    return raw


def _prepare_parent(path, label):
    parent = path.parent
    try:
        if parent.exists() and not parent.is_dir():
            raise ValueError(f"{label}目录无效")
        parent.mkdir(parents=True, exist_ok=True)
    except ValueError:
        raise
    except OSError:
        raise OSError(f"无法创建{label}目录") from None


def _atomic_write(path, raw, label):
    try:
        if path.is_symlink():
            raise ValueError(f"{label}不能是符号链接")
        if path.exists() and not path.is_file():
            raise ValueError(f"{label}路径不是普通文件")
    except ValueError:
        raise
    except OSError:
        raise OSError(f"无法检查{label}路径") from None
    output = QSaveFile(str(path))
    output.setDirectWriteFallback(False)
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(f"无法创建{label}临时文件")
    if output.write(raw) != len(raw):
        output.cancelWriting()
        raise OSError(f"写入{label}不完整")
    if not output.commit():
        output.cancelWriting()
        raise OSError(f"无法原子保存{label}")


def _validate_shape(shape):
    if not isinstance(shape, dict):
        raise ValueError("个人图型必须是字典")
    _assert_json_value(shape, "个人图型")
    try:
        check_shape(shape)
    except ValueError as exc:
        message = str(exc)
        if not _has_chinese(message):
            message = "个人图型不符合 shape_library.check 标准"
        raise ValueError(message) from None
    except (AttributeError, IndexError, KeyError, RecursionError, TypeError):
        raise ValueError("个人图型不符合 shape_library.check 标准") from None


class ShapeCatalog:
    """Persistent per-template category and favorite metadata."""

    def __init__(self, directory):
        try:
            self.directory = Path(directory)
        except TypeError:
            raise ValueError("图型目录无效") from None
        self.path = self.directory / FILENAME
        self.lock_path = self.directory / LOCK_FILENAME

    def _ensure_directory(self):
        try:
            exists = self.directory.exists()
            is_directory = self.directory.is_dir() if exists else False
        except OSError:
            raise OSError("无法检查图型目录") from None
        if exists and not is_directory:
            raise OSError("图型目录无效")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise OSError("无法创建图型目录") from None

    def _load(self):
        try:
            exists = self.directory.exists()
            is_directory = self.directory.is_dir() if exists else False
        except OSError:
            raise OSError("无法检查图型目录") from None
        if not exists:
            return {}
        if not is_directory:
            raise OSError("图型目录无效")
        try:
            if self.path.is_symlink():
                raise ValueError("图型目录文件不能是符号链接")
            if not self.path.exists():
                return {}
            if not self.path.is_file():
                raise ValueError("图型目录路径不是普通文件")
        except ValueError:
            raise
        except OSError:
            raise OSError("无法检查图型目录文件") from None
        raw = _read_limited(self.path, "图型目录文件", MAX_CATALOG_BYTES)
        data = _decode_json(raw, "图型目录文件", MAX_CATALOG_BYTES)
        return _normalize_metadata(data)

    def _lock(self):
        self._ensure_directory()
        try:
            if self.lock_path.is_symlink():
                raise ValueError("图型目录锁文件不能是符号链接")
        except OSError:
            raise OSError("无法检查图型目录锁文件") from None
        lock = QLockFile(str(self.lock_path))
        if not lock.tryLock(0):
            raise OSError("图型目录正被其他窗口写入或目录不可写，请稍后重试")
        return lock

    def _write(self, data):
        normalized = _normalize_metadata(data)
        raw = _encode_json(normalized, "图型目录文件", MAX_CATALOG_BYTES)
        _atomic_write(self.path, raw, "图型目录文件")

    def list_all(self):
        return deepcopy(self._load())

    def get(self, name, default=None):
        _validate_name(name)
        data = self._load()
        if name not in data:
            return deepcopy(default)
        return deepcopy(data[name])

    def metadata(self, name):
        _validate_name(name)
        data = self._load()
        return data.get(name, {"category": "", "favorite": False})

    def save(self, name, metadata):
        _validate_name(name)
        record = _normalize_record(metadata)
        lock = self._lock()
        try:
            data = self._load()
            data[name] = record
            self._write(data)
        finally:
            lock.unlock()
        return deepcopy(record)

    def update(self, name, *, category=_MISSING, favorite=_MISSING):
        _validate_name(name)
        if category is _MISSING and favorite is _MISSING:
            raise ValueError("至少需要提供分类或收藏状态")
        normalized_category = (
            _MISSING if category is _MISSING else _normalize_category(category)
        )
        normalized_favorite = (
            _MISSING if favorite is _MISSING else _validate_favorite(favorite)
        )
        lock = self._lock()
        try:
            data = self._load()
            record = data.setdefault(
                name,
                {"category": "", "favorite": False},
            )
            if normalized_category is not _MISSING:
                record["category"] = normalized_category
            if normalized_favorite is not _MISSING:
                record["favorite"] = normalized_favorite
            self._write(data)
        finally:
            lock.unlock()
        return deepcopy(record)

    def set_category(self, name, category):
        return self.update(name, category=category)

    def set_favorite(self, name, favorite=True):
        return self.update(name, favorite=favorite)

    def toggle_favorite(self, name):
        _validate_name(name)
        lock = self._lock()
        try:
            data = self._load()
            record = data.setdefault(
                name,
                {"category": "", "favorite": False},
            )
            record["favorite"] = not record["favorite"]
            self._write(data)
        finally:
            lock.unlock()
        return deepcopy(record)

    def rename(self, old, new):
        _validate_name(old, "原图型名称")
        _validate_name(new, "新图型名称")
        lock = self._lock()
        try:
            data = self._load()
            if old not in data:
                raise ValueError("要重命名的图型元数据不存在")
            if new in data:
                raise ValueError("新图型名称的元数据已存在，禁止覆盖")
            renamed = {}
            for name, record in data.items():
                renamed[new if name == old else name] = record
            self._write(renamed)
        finally:
            lock.unlock()

    def remove(self, name):
        _validate_name(name)
        lock = self._lock()
        try:
            data = self._load()
            if name not in data:
                raise ValueError("要删除的图型元数据不存在")
            del data[name]
            self._write(data)
        finally:
            lock.unlock()


def export_shape(path, name, shape, *, category="", favorite=False):
    """Atomically export one personal shape with validated metadata."""
    _validate_name(name)
    metadata = _normalize_record(
        {"category": category, "favorite": favorite}
    )
    _validate_shape(shape)
    target = _shape_path(path, "个人图型导出")
    document = {
        "format": FORMAT,
        "name": name,
        "metadata": metadata,
        "shape": shape,
    }
    raw = _encode_json(document, "个人图型导出", MAX_BYTES)
    _prepare_parent(target, "个人图型导出")
    _atomic_write(target, raw, "个人图型导出")
    return deepcopy(document)


def import_shape(path):
    """Read one strict personal shape JSON file without saving or executing it."""
    source = _shape_path(path, "个人图型导入")
    raw = _read_limited(source, "个人图型文件", MAX_BYTES)
    document = _decode_json(raw, "个人图型文件", MAX_BYTES)
    if (
        type(document) is not dict
        or set(document) != _EXPORT_FIELDS
        or document.get("format") != FORMAT
    ):
        raise ValueError("个人图型 JSON 文件结构或格式无效")
    name = _validate_name(document["name"])
    metadata = _normalize_record(document["metadata"])
    shape = document["shape"]
    _validate_shape(shape)
    return {
        "name": name,
        "metadata": metadata,
        "shape": shape,
    }
