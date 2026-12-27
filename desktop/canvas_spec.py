"""Canvas symbol and move validation without UI dependencies."""
import math
import re


SHAPES = frozenset(("circle", "square", "triangle", "diamond", "cross"))
STYLE_KEYS = frozenset(("shape", "fill", "edge", "width", "alpha"))
COLOR = re.compile(r"^(?:#[0-9a-fA-F]{6}|none)$")


def _is_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _is_finite_number(value):
    if not _is_number(value):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _valid_color(value):
    return isinstance(value, str) and COLOR.fullmatch(value) is not None


def _validate_symbol_style(group, style):
    if not isinstance(style, dict):
        raise ValueError(f"组 {group!r} 的样式必须是字典")
    for key in style:
        if key not in STYLE_KEYS:
            raise ValueError(f"组 {group!r} 的样式包含未知字段 {key!r}")
    if "shape" in style:
        shape = style["shape"]
        if not isinstance(shape, str) or shape not in SHAPES:
            raise ValueError("shape 必须是 circle、square、triangle、diamond 或 cross")
    for key in ("fill", "edge"):
        if key in style and not _valid_color(style[key]):
            raise ValueError(f"{key} 必须是 #rrggbb 或 none")
    if "width" in style:
        width = style["width"]
        if isinstance(width, bool) or not isinstance(width, int) or not 0 <= width <= 40:
            raise ValueError("width 必须是 0 到 40 的整数")
    if "alpha" in style:
        alpha = style["alpha"]
        if isinstance(alpha, bool) or not isinstance(alpha, int) or not 5 <= alpha <= 100:
            raise ValueError("alpha 必须是 5 到 100 的整数")


def _validate_symbols(symbols):
    if not isinstance(symbols, dict):
        raise ValueError("symbols 必须是字典")
    for group, style in symbols.items():
        if not isinstance(group, str):
            raise ValueError("symbols 的组名必须是字符串")
        _validate_symbol_style(group, style)


def _validate_moves(moves):
    if not isinstance(moves, dict):
        raise ValueError("moves 必须是字典")
    for marker, offset in moves.items():
        if not isinstance(marker, str):
            raise ValueError("moves 的标识必须是字符串")
        if not marker:
            raise ValueError("moves 的标识不能为空")
        if not isinstance(offset, list) or len(offset) != 2:
            raise ValueError("移动量必须是包含 dx、dy 的二元列表")
        for name, value in zip(("dx", "dy"), offset):
            if not _is_finite_number(value) or not -1 <= value <= 1:
                raise ValueError(f"{name} 必须是 -1 到 1 的有限数字")


def validate_canvas(fine):
    """Validate only the optional symbols and moves fields in a canvas spec."""
    if not isinstance(fine, dict):
        raise ValueError("fine 必须是字典")
    if "symbols" in fine:
        _validate_symbols(fine["symbols"])
    if "moves" in fine:
        _validate_moves(fine["moves"])


def symbol_style(fine, name):
    """Return a new style dictionary merging the global and named group styles."""
    validate_canvas(fine)
    if not isinstance(name, str):
        raise ValueError("组名必须是字符串")
    symbols = fine.get("symbols", {})
    style = dict(symbols.get("", {}))
    style.update(symbols.get(name, {}))
    return style
