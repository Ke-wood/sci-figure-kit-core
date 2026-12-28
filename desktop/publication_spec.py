"""Publication specification validation without UI dependencies."""

import math


DEFAULT_DPI = 300
MAX_PIXELS = 40_000_000
ALLOWED_DPI = frozenset((150, 300, 600, 1200))
ALLOWED_FAMILIES = frozenset((
    "Arial",
    "Times New Roman",
    "DejaVu Sans",
    "DejaVu Serif",
    "Microsoft YaHei",
))
FIELD_RANGES = {
    "width_mm": (50, 300),
    "height_mm": (40, 360),
    "font_pt": (5, 22),
    "stroke_pt": (0.2, 4),
}
ALLOWED_KEYS = frozenset((*FIELD_RANGES, "dpi", "family"))


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _validate_range(name, value):
    lower, upper = FIELD_RANGES[name]
    if not _is_finite_number(value) or not lower <= value <= upper:
        raise ValueError(f"{name} 必须是 {lower} 到 {upper} 范围内的有限数字")


def _validate_dpi(value):
    if isinstance(value, bool) or not isinstance(value, int) or value not in ALLOWED_DPI:
        raise ValueError("dpi 必须是 150、300、600 或 1200 的整数")


def _validate_family(value):
    if not isinstance(value, str) or value not in ALLOWED_FAMILIES:
        raise ValueError(
            "family 必须是 Arial、Times New Roman、DejaVu Sans、"
            "DejaVu Serif 或 Microsoft YaHei"
        )


def _validate_dimensions(width_mm, height_mm):
    _validate_range("width_mm", width_mm)
    _validate_range("height_mm", height_mm)


def pixel_size(width_mm, height_mm, dpi=DEFAULT_DPI):
    """Return floor-rounded pixel dimensions and enforce the pixel limit."""
    _validate_dimensions(width_mm, height_mm)
    _validate_dpi(dpi)
    width_px = math.floor(width_mm * dpi / 25.4)
    height_px = math.floor(height_mm * dpi / 25.4)
    if width_px * height_px > MAX_PIXELS:
        raise ValueError("输出像素数超过 4000 万")
    return width_px, height_px


def validate_publication(spec):
    """Validate the optional publication fields in a specification dictionary."""
    if not isinstance(spec, dict):
        raise ValueError("spec 必须是字典")

    for key in spec:
        if key not in ALLOWED_KEYS:
            raise ValueError(f"spec 包含不允许的字段 {key!r}")

    for key in ("font_pt", "stroke_pt"):
        if key in spec:
            _validate_range(key, spec[key])
    if "dpi" in spec:
        _validate_dpi(spec["dpi"])
    if "family" in spec:
        _validate_family(spec["family"])

    has_width = "width_mm" in spec
    has_height = "height_mm" in spec
    if has_width != has_height:
        raise ValueError("width_mm 和 height_mm 必须同时提供")
    if has_width and has_height:
        _validate_dimensions(spec["width_mm"], spec["height_mm"])
        pixel_size(
            spec["width_mm"],
            spec["height_mm"],
            spec.get("dpi", DEFAULT_DPI),
        )
