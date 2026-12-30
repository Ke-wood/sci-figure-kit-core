"""Personal workflow templates stored in an isolated SQLite database."""

from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3


DATABASE = "flow-templates.sqlite3"
_TABLE = "flow_templates"
_MAX_NAME = 80
_TOP_FIELDS = frozenset((
    "op",
    "import_name",
    "analysis",
    "graphs",
    "layout",
    "export",
))
_ANALYSIS_FIELDS = frozenset(("name", "extension", "unit"))
_GRAPH_FIELDS = frozenset(("name", "view", "style", "points", "extensions"))
_LAYOUT_FIELDS = frozenset(("name", "columns"))


def _template_name(name):
    if not isinstance(name, str) or not name.strip() or not name.isprintable():
        raise ValueError("模板名称必须是非空可打印字符串")
    return name


def _object_name(name, label):
    if (
        not isinstance(name, str)
        or not name
        or len(name) > _MAX_NAME
        or name.strip() != name
        or not name.isprintable()
    ):
        raise ValueError(f"{label}应为 1 至 80 个可见字符")
    return name


def _validate_command(cmd):
    if not isinstance(cmd, dict) or cmd.get("op") != "workflow":
        raise ValueError("只允许保存 workflow 命令")
    if any(not isinstance(key, str) for key in cmd) or set(cmd) - _TOP_FIELDS:
        raise ValueError("workflow 模板包含未授权字段")

    export = cmd.get("export", False)
    if type(export) is not bool:
        raise ValueError("export 必须是布尔值")
    if export and "layout" not in cmd:
        raise ValueError("整页导出需要 layout")

    names = []
    if "import_name" in cmd:
        names.append(_object_name(cmd["import_name"], "导入表名称"))

    if "analysis" in cmd:
        spec = cmd["analysis"]
        if not isinstance(spec, dict) or set(spec) != _ANALYSIS_FIELDS:
            raise ValueError("analysis 必须包含且仅包含 name、extension、unit")
        names.append(_object_name(spec["name"], "分析名称"))
        if not isinstance(spec["extension"], dict):
            raise ValueError("analysis.extension 必须是对象")
        unit = spec["unit"]
        if (
            not isinstance(unit, str)
            or not unit.strip()
            or len(unit) > 100
            or not unit.isprintable()
        ):
            raise ValueError("analysis.unit 必须是非空可打印字符串")

    graphs = cmd.get("graphs")
    if not isinstance(graphs, list) or len(graphs) > 8:
        raise ValueError("graphs 必须是元素不超过 8 个的列表")
    if "analysis" not in cmd and not graphs:
        raise ValueError("workflow 至少需要 analysis 或 graphs")

    for index, spec in enumerate(graphs, 1):
        if (
            not isinstance(spec, dict)
            or "name" not in spec
            or set(spec) - _GRAPH_FIELDS
        ):
            raise ValueError(f"第 {index} 张图形包含无效字段")
        names.append(_object_name(spec["name"], f"第 {index} 张图形名称"))
        if "view" in spec and not isinstance(spec["view"], str):
            raise ValueError(f"第 {index} 张图形的 view 必须是字符串")
        if "style" in spec and not isinstance(spec["style"], dict):
            raise ValueError(f"第 {index} 张图形的 style 必须是对象")
        if "points" in spec and type(spec["points"]) is not bool:
            raise ValueError(f"第 {index} 张图形的 points 必须是布尔值")
        if "extensions" in spec and not isinstance(spec["extensions"], list):
            raise ValueError(f"第 {index} 张图形的 extensions 必须是列表")

    if "layout" in cmd:
        spec = cmd["layout"]
        if not isinstance(spec, dict) or set(spec) != _LAYOUT_FIELDS:
            raise ValueError("layout 必须包含且仅包含 name、columns")
        names.append(_object_name(spec["name"], "版面名称"))
        columns = spec["columns"]
        if type(columns) is not int or not 1 <= columns <= len(graphs):
            raise ValueError("layout.columns 必须与图形列数匹配")

    seen = set()
    for name in names:
        key = name.casefold()
        if key in seen:
            raise ValueError("workflow 中的对象名称不能重复")
        seen.add(key)


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"invalid constant {value}")


def _encode(cmd):
    try:
        return json.dumps(
            cmd,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (OverflowError, RecursionError, TypeError, ValueError):
        raise ValueError("工作流模板包含无法保存的值") from None


def _decode(raw):
    if not isinstance(raw, str):
        raise ValueError("工作流模板内容无效")
    try:
        return json.loads(
            raw,
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except (RecursionError, TypeError, ValueError):
        raise ValueError("工作流模板内容损坏") from None


def _decode_command(raw):
    cmd = _decode(raw)
    _validate_command(cmd)
    return cmd


def _database(directory):
    try:
        folder = Path(directory)
    except TypeError:
        raise ValueError("工作流模板目录无效") from None
    return folder, folder / DATABASE


def _select(directory, sql, parameters=()):
    folder, path = _database(directory)
    if folder.exists() and not folder.is_dir():
        raise OSError("工作流模板目录无效")
    if not path.is_file():
        return []
    try:
        with closing(sqlite3.connect(path, timeout=1)) as db:
            return db.execute(sql, parameters).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return []
        raise


def save(directory, name, cmd):
    """Save a copied workflow command under a unique template name."""
    _template_name(name)
    _validate_command(cmd)
    payload = _encode(cmd)
    folder, path = _database(directory)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise OSError("无法创建工作流模板目录") from None
    if not folder.is_dir():
        raise OSError("工作流模板目录无效")
    try:
        with closing(sqlite3.connect(path, timeout=1)) as db:
            db.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_TABLE} (
                    name TEXT PRIMARY KEY,
                    command TEXT NOT NULL
                )
                """
            )
            try:
                with db:
                    db.execute(
                        f"INSERT INTO {_TABLE}(name, command) VALUES (?, ?)",
                        (name, payload),
                    )
            except sqlite3.IntegrityError:
                raise ValueError("同名工作流模板已存在") from None
    except sqlite3.Error:
        raise OSError("无法保存工作流模板") from None


def load(directory, name):
    """Return an independent copy of a saved workflow command, or None."""
    _template_name(name)
    rows = _select(
        directory,
        f"SELECT command FROM {_TABLE} WHERE name = ?",
        (name,),
    )
    if not rows:
        return None
    try:
        return _decode_command(rows[0][0])
    except ValueError:
        return None


def names(directory):
    """Return valid template names from the directory's template database."""
    rows = _select(
        directory,
        f"SELECT name, command FROM {_TABLE} ORDER BY name",
    )
    result = []
    for name, payload in rows:
        try:
            _template_name(name)
            _decode_command(payload)
        except (RecursionError, TypeError, ValueError):
            continue
        result.append(name)
    return sorted(result)


def _renamed(name, reserved):
    index = 2
    while True:
        suffix = f" {index}"
        prefix = name[: _MAX_NAME - len(suffix)].rstrip()
        candidate = prefix + suffix
        key = candidate.casefold()
        if key not in reserved:
            reserved.add(key)
            return candidate
        index += 1


def instantiate(cmd, used):
    """Deep-copy a workflow command and rename new objects around used names."""
    _validate_command(cmd)
    if isinstance(used, (str, bytes)):
        raise ValueError("已有对象名集合无效")
    try:
        existing = list(used)
    except TypeError:
        raise ValueError("已有对象名集合无效") from None
    used_keys = set()
    for name in existing:
        if not isinstance(name, str):
            raise ValueError("已有对象名集合无效")
        used_keys.add(name.casefold())

    result = deepcopy(cmd)
    references = []
    if "import_name" in result:
        references.append((result, "import_name"))
    if "analysis" in result:
        references.append((result["analysis"], "name"))
    for graph in result["graphs"]:
        references.append((graph, "name"))
    if "layout" in result:
        references.append((result["layout"], "name"))

    reserved = set(used_keys)
    reserved.update(container[key].casefold() for container, key in references)
    for container, key in references:
        original = container[key]
        if original.casefold() in used_keys:
            container[key] = _renamed(original, reserved)
    return result
