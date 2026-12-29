"""Validation for canvas label appearance settings without UI dependencies."""

import re


_FIELDS = frozenset(("text", "size", "bold", "color", "rotation"))
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_TEXT_KEY = re.compile(r"[0-9]+:(?:x|y|heading|left|right)")


def _is_printable_text(value, minimum, maximum):
    return (
        isinstance(value, str)
        and minimum <= len(value) <= maximum
        and value.isprintable()
    )


def _validate_fields(key, fields):
    if not isinstance(fields, dict):
        raise ValueError(f"标签 {key!r} 的外观设置必须是字典")
    for field in fields:
        if field not in _FIELDS:
            raise ValueError(f"标签 {key!r} 包含未知字段 {field!r}")
    if "text" in fields:
        if key != "title" and _TEXT_KEY.fullmatch(key) is None:
            raise ValueError(f"标签 {key!r} 不允许修改文字")
        if not _is_printable_text(fields["text"], 1, 100):
            raise ValueError("text 必须是 1 到 100 个可打印字符")
    if "size" in fields:
        size = fields["size"]
        if isinstance(size, bool) or not isinstance(size, int) or not 6 <= size <= 32:
            raise ValueError("size 必须是 6 到 32 的整数")
    if "bold" in fields and not isinstance(fields["bold"], bool):
        raise ValueError("bold 必须是布尔值")
    if "color" in fields:
        color = fields["color"]
        if not isinstance(color, str) or _COLOR.fullmatch(color) is None:
            raise ValueError("color 必须是 #RRGGBB")
    if "rotation" in fields:
        rotation = fields["rotation"]
        if (
            isinstance(rotation, bool)
            or not isinstance(rotation, int)
            or not -90 <= rotation <= 90
        ):
            raise ValueError("rotation 必须是 -90 到 90 的整数")


def validate_labels(value):
    """Validate label appearance overrides without changing the input."""
    if not isinstance(value, dict):
        raise ValueError("文字外观设置必须是字典")
    if len(value) > 100:
        raise ValueError("文字外观设置最多包含 100 项")
    for key, fields in value.items():
        if (
            not isinstance(key, str)
            or not key
            or len(key) > 200
            or not key.isprintable()
        ):
            raise ValueError("标签键必须是非空、可打印且不超过 200 字符的字符串")
        _validate_fields(key, fields)
