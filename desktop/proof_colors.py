"""Heuristic color distinguishability checks without third-party dependencies.

This module provides screening hints only. 结果仅为启发式筛查提示，
非认证，也不代表无障碍、印刷或色觉认证结论。

Sources used for the calculations:
- sRGB transfer functions: IEC 61966-2-1:1999.
- Relative luminance and contrast against white: W3C WCAG 2.1 relative
  luminance formula. The 3.0:1 threshold is informed by WCAG 2.1 SC 1.4.11
  for non-text graphics, but the result here remains heuristic.
- Red-green simulations: the severity 1.0 protanopia and deuteranopia
  linear-RGB matrices from Machado, Oliveira & Fernandes (2009),
  "A Physiologically-based Model for Simulation of Color Vision
  Deficiency", IEEE Transactions on Visualization and Computer Graphics
  15(6), 1291-1298.

Explicit empirical thresholds（明确经验阈值，均为启发式筛查参数）:
- identical colors: normalized #rrggbb strings match, case-insensitively;
- low contrast against white: contrast ratio below 3.0:1;
- close grayscale tones: absolute WCAG relative-luminance gap below 0.08;
- close red-green simulation: Euclidean distance below 0.12 in sRGB after
  applying a linear-RGB matrix, clipping to [0, 1], and sRGB encoding;
- pairwise checks cover at most the first 16 groups, and the returned list
  contains at most 6 hints.
"""
import math
import re


MAX_RISKS = 6
MAX_COMPARE_COLORS = 16
MAX_REPORTED_ITEMS = 3
MIN_WHITE_CONTRAST = 3.0
MAX_GRAY_LUMINANCE_GAP = 0.08
MIN_CVD_DISTANCE = 0.12

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# Machado, Oliveira & Fernandes (2009), severity 1.0.
_PROTANOPIA_MATRIX = (
    (0.152286, 1.052583, -0.204868),
    (0.114503, 0.786281, 0.099216),
    (-0.003882, -0.048116, 1.051998),
)
_DEUTERANOPIA_MATRIX = (
    (0.367322, 0.860646, -0.227968),
    (0.280085, 0.672501, 0.047413),
    (-0.011820, 0.042940, 0.968881),
)
_CVD_SIMULATIONS = (
    ("红色盲", _PROTANOPIA_MATRIX),
    ("绿色盲", _DEUTERANOPIA_MATRIX),
)


class _ColorEntry:
    __slots__ = ("name", "hex_value", "linear", "luminance")

    def __init__(self, name, hex_value, linear, luminance):
        self.name = name
        self.hex_value = hex_value
        self.linear = linear
        self.luminance = luminance


def _srgb_to_linear(rgb):
    linear = []
    for value in rgb:
        if value <= 0.04045:
            linear.append(value / 12.92)
        else:
            linear.append(((value + 0.055) / 1.055) ** 2.4)
    return tuple(linear)


def _linear_to_srgb(rgb):
    encoded = []
    for value in rgb:
        value = min(1.0, max(0.0, value))
        if value <= 0.0031308:
            encoded.append(12.92 * value)
        else:
            encoded.append(1.055 * (value ** (1.0 / 2.4)) - 0.055)
    return tuple(encoded)


def _relative_luminance(linear_rgb):
    red, green, blue = linear_rgb
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _parse_color(color):
    red = int(color[1:3], 16) / 255.0
    green = int(color[3:5], 16) / 255.0
    blue = int(color[5:7], 16) / 255.0
    linear = _srgb_to_linear((red, green, blue))
    return linear, _relative_luminance(linear)


def _apply_matrix(linear_rgb, matrix):
    simulated = []
    for row in matrix:
        value = (
            row[0] * linear_rgb[0]
            + row[1] * linear_rgb[1]
            + row[2] * linear_rgb[2]
        )
        simulated.append(min(1.0, max(0.0, value)))
    return tuple(simulated)


def _rgb_distance(first, second):
    return math.sqrt(
        sum(
            (left - right) ** 2
            for left, right in zip(first, second)
        )
    )


def _join_names(names, limit=MAX_REPORTED_ITEMS):
    shown = "、".join(names[:limit])
    if len(names) > limit:
        shown += f" 等 {len(names)} 组"
    return shown


def _duplicate_message(entries):
    groups_by_color = {}
    for entry in entries:
        groups_by_color.setdefault(entry.hex_value, []).append(entry.name)
    duplicates = [
        (hex_value, names)
        for hex_value, names in groups_by_color.items()
        if len(names) > 1
    ]
    if not duplicates:
        return None
    parts = [
        f"{_join_names(names)} 同为 {hex_value}"
        for hex_value, names in duplicates[:MAX_REPORTED_ITEMS]
    ]
    extra = len(duplicates) - MAX_REPORTED_ITEMS
    suffix = f"；另有 {extra} 种颜色重复" if extra > 0 else ""
    return "相同颜色：" + "；".join(parts) + suffix + "。"


def _white_contrast_message(entries):
    low_contrast = []
    for entry in entries:
        ratio = 1.05 / (entry.luminance + 0.05)
        if ratio < MIN_WHITE_CONTRAST:
            low_contrast.append((ratio, entry))
    if not low_contrast:
        return None
    low_contrast.sort(key=lambda item: item[0])
    parts = [
        f"{entry.name} {entry.hex_value} 约 {ratio:.2f}:1"
        for ratio, entry in low_contrast[:MAX_REPORTED_ITEMS]
    ]
    extra = len(low_contrast) - MAX_REPORTED_ITEMS
    suffix = f"；另有 {extra} 组同样低于阈值" if extra > 0 else ""
    return (
        f"低白底对比（低于经验阈值 {MIN_WHITE_CONTRAST:.1f}:1）："
        + "、".join(parts)
        + suffix
        + "。浅色图形在白色背景上可能难以辨认。"
    )


def _gray_close_message(entries):
    candidates = []
    for first_index in range(len(entries) - 1):
        first = entries[first_index]
        for second_index in range(first_index + 1, len(entries)):
            second = entries[second_index]
            if first.hex_value == second.hex_value:
                continue
            gap = abs(first.luminance - second.luminance)
            if gap < MAX_GRAY_LUMINANCE_GAP:
                candidates.append((gap, first_index, second_index, first, second))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    parts = [
        f"{first.name} 与 {second.name}（{gap:.3f}）"
        for gap, unused_first, unused_second, first, second
        in candidates[:MAX_REPORTED_ITEMS]
    ]
    extra = len(candidates) - MAX_REPORTED_ITEMS
    suffix = f"；另有 {extra} 对未展开" if extra > 0 else ""
    return (
        f"灰阶接近（相对亮度差低于经验阈值 "
        f"{MAX_GRAY_LUMINANCE_GAP:.3f}）："
        + "、".join(parts)
        + suffix
        + "。黑白打印时可能难以区分。"
    )


def _cvd_close_message(entries):
    simulations = []
    for label, matrix in _CVD_SIMULATIONS:
        encoded = [
            _linear_to_srgb(_apply_matrix(entry.linear, matrix))
            for entry in entries
        ]
        simulations.append((label, encoded))

    candidates = []
    for first_index in range(len(entries) - 1):
        first = entries[first_index]
        for second_index in range(first_index + 1, len(entries)):
            second = entries[second_index]
            if first.hex_value == second.hex_value:
                continue
            best = None
            for label, encoded in simulations:
                distance = _rgb_distance(
                    encoded[first_index],
                    encoded[second_index],
                )
                if best is None or distance < best[0]:
                    best = (distance, label)
            if best[0] < MIN_CVD_DISTANCE:
                candidates.append(
                    (best[0], best[1], first_index, second_index, first, second)
                )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[2], item[3]))
    parts = [
        f"{first.name} 与 {second.name}（{label} {distance:.3f}）"
        for distance, label, unused_first, unused_second, first, second
        in candidates[:MAX_REPORTED_ITEMS]
    ]
    extra = len(candidates) - MAX_REPORTED_ITEMS
    suffix = f"；另有 {extra} 对未展开" if extra > 0 else ""
    return (
        f"红绿色觉模拟接近（sRGB 距离低于经验阈值 "
        f"{MIN_CVD_DISTANCE:.3f}）："
        + "、".join(parts)
        + suffix
        + "。建议同时使用形状或线型区分。"
    )


def _comparison_limit_message(entries):
    if len(entries) <= MAX_COMPARE_COLORS:
        return None
    compared = entries[:MAX_COMPARE_COLORS]
    omitted = entries[MAX_COMPARE_COLORS:]
    return (
        f"输入共 {len(entries)} 组，灰阶与色觉的成对比较仅覆盖前 "
        f"{MAX_COMPARE_COLORS} 组（{compared[0].name} 至 {compared[-1].name}），"
        f"其余 {len(omitted)} 组（从 {omitted[0].name} 起）未参与这两项检查。"
    )


def color_risks(colors):
    """Return Chinese heuristic risk hints for a {group: "#rrggbb"} mapping.

    The function validates input, reports identical colors, low contrast
    against white, close grayscale relative luminance, and close protanopia
    or deuteranopia simulations. Results are screening hints, not an
    accessibility certification, and contain at most six entries.
    """
    if not isinstance(colors, dict):
        raise ValueError("colors 必须是 {组名: #rrggbb} 字典")

    entries = []
    for name, color in colors.items():
        if (
            not isinstance(name, str)
            or not name.strip()
            or not name.isprintable()
        ):
            raise ValueError("组名必须是非空可打印字符串")
        if not isinstance(color, str) or _HEX_COLOR.fullmatch(color) is None:
            raise ValueError(f"组 {name!r} 的颜色必须是 #rrggbb")
        normalized = color.lower()
        linear, luminance = _parse_color(normalized)
        entries.append(_ColorEntry(name, normalized, linear, luminance))

    if not entries:
        return []

    pairwise_entries = entries[:MAX_COMPARE_COLORS]
    warnings = []
    for message in (
        _duplicate_message(entries),
        _white_contrast_message(entries),
        _gray_close_message(pairwise_entries),
        _cvd_close_message(pairwise_entries),
        _comparison_limit_message(entries),
    ):
        if message is not None:
            warnings.append(message)
    return warnings[:MAX_RISKS]
