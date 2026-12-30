"""Convert supported SVG basic-shape attributes into Matplotlib paths."""

from collections.abc import Mapping
import math
import re

from fontTools.svgLib.path import parse_path
from matplotlib.path import Path
import numpy as np

MAX_PATH_LENGTH = 100_000
MAX_VALUE = 1e7
MAX_NUMBER_LENGTH = 64

_LENGTH_RE = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
    r"(?:[eE][+-]?[0-9]+)?(?:px)?"
)
_PATH_NUMBER_RE = re.compile(
    r"[-+]?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?|\.[0-9]+)"
    r"(?:[eE][-+]?[0-9]+)?"
)
_COMMANDS = frozenset("MmZzLlHhVvCcSsQqTtAa")
_WHITESPACE = frozenset(" \t\r\n")


def _empty_path():
    return Path(
        np.empty((0, 2), dtype=float),
        np.empty(0, dtype=Path.code_type),
    )


def _length(value, name, nonnegative=False):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"SVG 属性 {name} 必须是有限数值或 px 长度")
    if isinstance(value, str):
        text = value.strip()
        if (
            not text
            or len(text) > MAX_NUMBER_LENGTH
            or _LENGTH_RE.fullmatch(text) is None
        ):
            raise ValueError(f"SVG 属性 {name} 必须是数值或 px 长度")
        text = text[:-2] if text.endswith("px") else text
        try:
            number = float(text)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"SVG 属性 {name} 数值非法") from exc
    elif isinstance(value, (int, float)):
        try:
            number = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"SVG 属性 {name} 数值非法") from exc
    else:
        raise ValueError(f"SVG 属性 {name} 必须是有限数值或 px 长度")

    if not math.isfinite(number) or abs(number) > MAX_VALUE:
        raise ValueError(f"SVG 属性 {name} 超出安全范围")
    if nonnegative and number < 0.0:
        raise ValueError(f"SVG 属性 {name} 不能为负数")
    return 0.0 if number == 0.0 else number


def _required_length(attrs, name, nonnegative=False):
    if name not in attrs:
        raise ValueError(f"SVG 元素缺少属性 {name}")
    return _length(attrs[name], name, nonnegative=nonnegative)


def _optional_length(attrs, name, default=0.0, nonnegative=False):
    if name not in attrs:
        return default
    return _length(attrs[name], name, nonnegative=nonnegative)


def _scan_number(text, offset):
    match = _PATH_NUMBER_RE.match(text, offset)
    if match is None:
        raise ValueError("SVG 坐标必须是有限数值")
    token = match.group(0)
    if len(token) > MAX_NUMBER_LENGTH:
        raise ValueError("SVG 数值过长")
    try:
        number = float(token)
    except (OverflowError, ValueError) as exc:
        raise ValueError("SVG 坐标数值非法") from exc
    if not math.isfinite(number) or abs(number) > MAX_VALUE:
        raise ValueError("SVG 坐标超出安全范围")
    return number, match.end()


def _validate_path_data(data):
    if not isinstance(data, str):
        raise ValueError("SVG path 的 d 属性必须是字符串")
    if len(data) > MAX_PATH_LENGTH:
        raise ValueError("SVG path 数据过长")

    index = 0
    last = "start"
    while index < len(data):
        char = data[index]
        if char in _WHITESPACE:
            index += 1
            continue
        if char == ",":
            if last != "number":
                raise ValueError("SVG path 逗号位置非法")
            last = "comma"
            index += 1
            continue
        if char in _COMMANDS:
            if last == "comma":
                raise ValueError("SVG path 逗号位置非法")
            if last == "start" and char not in ("M", "m"):
                raise ValueError("SVG path 必须以 M 或 m 开始")
            last = "command"
            index += 1
            continue
        if last == "start":
            raise ValueError("SVG path 必须以 M 或 m 开始")
        _, index = _scan_number(data, index)
        last = "number"

    if last == "comma":
        raise ValueError("SVG path 不能以逗号结尾")


class _PathRecorder:
    def __init__(self):
        self.vertices = []
        self.codes = []
        self.start = None
        self.open = False

    @staticmethod
    def _point(value):
        try:
            x, y = value
        except (TypeError, ValueError) as exc:
            raise ValueError("SVG path 顶点格式非法") from exc
        if isinstance(x, bool) or isinstance(y, bool):
            raise ValueError("SVG path 顶点必须是有限数值")
        try:
            x = float(x)
            y = float(y)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError("SVG path 顶点必须是有限数值") from exc
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError("SVG path 顶点必须有限")
        return (x, y)

    def moveTo(self, point):
        self.start = self._point(point)
        self.vertices.append(self.start)
        self.codes.append(Path.MOVETO)
        self.open = True

    def lineTo(self, point):
        if not self.open:
            raise ValueError("SVG path 线段缺少起点")
        self.vertices.append(self._point(point))
        self.codes.append(Path.LINETO)

    def curveTo(self, *points):
        if not self.open or len(points) != 3:
            raise ValueError("SVG path 三次曲线非法")
        for point in points:
            self.vertices.append(self._point(point))
            self.codes.append(Path.CURVE4)

    def qCurveTo(self, *points):
        if not self.open or len(points) != 2:
            raise ValueError("SVG path 二次曲线非法")
        for point in points:
            self.vertices.append(self._point(point))
            self.codes.append(Path.CURVE3)

    def closePath(self):
        if not self.open or self.start is None:
            raise ValueError("SVG path 闭合路径缺少起点")
        self.vertices.append(self.start)
        self.codes.append(Path.CLOSEPOLY)
        self.open = False

    def endPath(self):
        self.open = False

    def finish(self):
        if not self.vertices:
            return _empty_path()
        return Path(self.vertices, self.codes)


def _execute_path(data):
    recorder = _PathRecorder()
    try:
        parse_path(data, recorder)
    except ValueError:
        raise
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError) as exc:
        raise ValueError("SVG path 数据非法") from exc
    return recorder.finish()


def _format(value):
    value = float(value)
    if value == 0.0:
        value = 0.0
    return repr(value)


def _path_geometry(attrs):
    if "d" not in attrs:
        return _empty_path()
    data = attrs["d"]
    _validate_path_data(data)
    return _execute_path(data)


def _rect_geometry(attrs):
    x = _optional_length(attrs, "x")
    y = _optional_length(attrs, "y")
    width = _required_length(attrs, "width", nonnegative=True)
    height = _required_length(attrs, "height", nonnegative=True)

    has_rx = "rx" in attrs
    has_ry = "ry" in attrs
    if not has_rx and not has_ry:
        rx = ry = 0.0
    elif has_rx and not has_ry:
        rx = ry = _length(attrs["rx"], "rx", nonnegative=True)
    elif has_ry and not has_rx:
        rx = ry = _length(attrs["ry"], "ry", nonnegative=True)
    else:
        rx = _length(attrs["rx"], "rx", nonnegative=True)
        ry = _length(attrs["ry"], "ry", nonnegative=True)

    if width == 0.0 or height == 0.0 or rx == 0.0 or ry == 0.0:
        data = (
            f"M{_format(x)} {_format(y)} H{_format(x + width)} "
            f"V{_format(y + height)} H{_format(x)} Z"
        )
        return _execute_path(data)

    rx = min(rx, width / 2.0)
    ry = min(ry, height / 2.0)
    right = x + width
    bottom = y + height
    data = (
        f"M{_format(x + rx)} {_format(y)} "
        f"H{_format(right - rx)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(right)} {_format(y + ry)} "
        f"V{_format(bottom - ry)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(right - rx)} {_format(bottom)} "
        f"H{_format(x + rx)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(x)} {_format(bottom - ry)} "
        f"V{_format(y + ry)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(x + rx)} {_format(y)} Z"
    )
    return _execute_path(data)


def _ellipse_data(cx, cy, rx, ry):
    return (
        f"M{_format(cx - rx)} {_format(cy)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(cx + rx)} {_format(cy)} "
        f"A{_format(rx)} {_format(ry)} 0 0 1 {_format(cx - rx)} {_format(cy)} Z"
    )


def _circle_geometry(attrs):
    cx = _optional_length(attrs, "cx")
    cy = _optional_length(attrs, "cy")
    radius = _required_length(attrs, "r", nonnegative=True)
    return _execute_path(_ellipse_data(cx, cy, radius, radius))


def _ellipse_geometry(attrs):
    cx = _optional_length(attrs, "cx")
    cy = _optional_length(attrs, "cy")
    rx = _required_length(attrs, "rx", nonnegative=True)
    ry = _required_length(attrs, "ry", nonnegative=True)
    return _execute_path(_ellipse_data(cx, cy, rx, ry))


def _line_geometry(attrs):
    x1 = _optional_length(attrs, "x1")
    y1 = _optional_length(attrs, "y1")
    x2 = _optional_length(attrs, "x2")
    y2 = _optional_length(attrs, "y2")
    return _execute_path(
        f"M{_format(x1)} {_format(y1)} L{_format(x2)} {_format(y2)}"
    )


def _points_geometry(raw, closed):
    if not isinstance(raw, str):
        raise ValueError("SVG points 必须是字符串")
    if len(raw) > MAX_PATH_LENGTH:
        raise ValueError("SVG points 数据过长")

    values = []
    index = 0
    last = "start"
    while index < len(raw):
        char = raw[index]
        if char in _WHITESPACE:
            index += 1
            continue
        if char == ",":
            if last != "number":
                raise ValueError("SVG points 逗号位置非法")
            last = "comma"
            index += 1
            continue
        number, index = _scan_number(raw, index)
        values.append(number)
        last = "number"

    if last == "comma" or len(values) % 2:
        raise ValueError("SVG points 必须是成对坐标")
    if not values:
        return _empty_path()

    pairs = [
        f"{_format(values[i])} {_format(values[i + 1])}"
        for i in range(0, len(values), 2)
    ]
    data = "M" + " L".join(pairs)
    if closed:
        data += " Z"
    return _execute_path(data)


def _polyline_geometry(attrs):
    if "points" not in attrs:
        return _empty_path()
    return _points_geometry(attrs["points"], closed=False)


def _polygon_geometry(attrs):
    if "points" not in attrs:
        return _empty_path()
    return _points_geometry(attrs["points"], closed=True)


_HANDLERS = {
    "path": _path_geometry,
    "rect": _rect_geometry,
    "circle": _circle_geometry,
    "ellipse": _ellipse_geometry,
    "line": _line_geometry,
    "polyline": _polyline_geometry,
    "polygon": _polygon_geometry,
}


def geometry(tag, attrs):
    """Return the untransformed Matplotlib Path for a supported SVG shape."""
    if not isinstance(tag, str) or not tag:
        raise ValueError("SVG 标签必须是字符串")
    if tag.startswith("{") and "}" in tag:
        tag = tag.split("}", 1)[1]
    handler = _HANDLERS.get(tag)
    if handler is None:
        raise ValueError(f"不支持 SVG 几何标签：{tag[:60]}")
    if not isinstance(attrs, Mapping):
        raise ValueError("SVG attrs 必须是属性映射")
    return handler(attrs)
