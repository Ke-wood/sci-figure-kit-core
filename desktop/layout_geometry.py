"""Panel snapping and alignment geometry in millimetres without UI dependencies."""

ALIGN_MODES = (
    "left",
    "right",
    "top",
    "bottom",
    "center_x",
    "center_y",
    "distribute_x",
    "distribute_y",
)

_EPS = 1e-9


def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def _snap_axis(value, size, extent, lines, tolerance):
    low = 0
    high = max(0, extent - size)
    limit = max(0, tolerance)
    best = None
    for target in lines:
        for anchor in (0.0, size / 2.0, size):
            delta = target - (value + anchor)
            distance = abs(delta)
            if distance > limit + _EPS:
                continue
            candidate = _clamp(value + delta, low, high)
            if abs(candidate + anchor - target) > _EPS:
                continue
            if best is None or distance < best[0] - _EPS:
                best = (distance, candidate, target)
    if best is None:
        return _clamp(value, low, high), None
    return best[1], best[2]


def snap(panel, others, width, height, tolerance):
    """Snap a panel to page lines and other panels, then clamp it inside the page.

    Returns the updated panel copy and the vertical and horizontal guide
    coordinates when snapping occurred, otherwise None for each axis.
    """
    x_lines = [0.0, width / 2.0, float(width)]
    y_lines = [0.0, height / 2.0, float(height)]
    for other in others:
        left = other["x"]
        top = other["y"]
        x_lines.extend((left, left + other["w"] / 2.0, left + other["w"]))
        y_lines.extend((top, top + other["h"] / 2.0, top + other["h"]))

    x, vertical_guide = _snap_axis(panel["x"], panel["w"], width, x_lines, tolerance)
    y, horizontal_guide = _snap_axis(panel["y"], panel["h"], height, y_lines, tolerance)

    updated = dict(panel)
    updated["x"] = x
    updated["y"] = y
    return updated, vertical_guide, horizontal_guide


def _selected_indices(panels, indices):
    try:
        raw = list(indices)
    except TypeError as exc:
        raise ValueError("选中下标必须是整数集合") from exc
    selected = set()
    for index in raw:
        if isinstance(index, bool) or not isinstance(index, int):
            raise ValueError("选中下标必须是整数")
        if not 0 <= index < len(panels):
            raise ValueError(f"选中下标越界：{index}")
        selected.add(index)
    return sorted(selected)


def _align_edges(result, selected, mode):
    if mode == "left":
        target = min(result[i]["x"] for i in selected)
        for i in selected:
            result[i]["x"] = target
    elif mode == "right":
        target = max(result[i]["x"] + result[i]["w"] for i in selected)
        for i in selected:
            result[i]["x"] = target - result[i]["w"]
    elif mode == "top":
        target = min(result[i]["y"] for i in selected)
        for i in selected:
            result[i]["y"] = target
    elif mode == "bottom":
        target = max(result[i]["y"] + result[i]["h"] for i in selected)
        for i in selected:
            result[i]["y"] = target - result[i]["h"]
    elif mode == "center_x":
        left = min(result[i]["x"] for i in selected)
        right = max(result[i]["x"] + result[i]["w"] for i in selected)
        target = (left + right) / 2.0
        for i in selected:
            result[i]["x"] = target - result[i]["w"] / 2.0
    elif mode == "center_y":
        top = min(result[i]["y"] for i in selected)
        bottom = max(result[i]["y"] + result[i]["h"] for i in selected)
        target = (top + bottom) / 2.0
        for i in selected:
            result[i]["y"] = target - result[i]["h"] / 2.0


def _distribute(result, selected, axis):
    order = sorted(selected, key=lambda i: (result[i][axis], i))
    first = result[order[0]]
    last = result[order[-1]]
    size_key = "w" if axis == "x" else "h"
    span = last[axis] + last[size_key] - first[axis]
    total = sum(result[i][size_key] for i in order)
    remaining = span - total
    scale = max(1.0, abs(span))
    if remaining < -_EPS * scale:
        label = "横向" if axis == "x" else "纵向"
        raise ValueError(f"所选面板{label}空间不足，无法等距分布")
    gap = max(0.0, remaining) / (len(order) - 1)
    cursor = first[axis] + first[size_key] + gap
    for i in order[1:-1]:
        result[i][axis] = cursor
        cursor += result[i][size_key] + gap


def align(panels, indices, mode):
    """Align or evenly distribute selected panels and return a new full list.

    The input panels are not modified. Unselected panels are copied unchanged.
    """
    if mode not in ALIGN_MODES:
        raise ValueError(f"不支持的对齐方式：{mode}")
    selected = _selected_indices(panels, indices)
    if mode in ("distribute_x", "distribute_y"):
        if len(selected) < 3:
            raise ValueError("等距分布至少需要选择 3 个面板")
    elif len(selected) < 2:
        raise ValueError("对齐至少需要选择 2 个面板")

    result = [dict(panel) for panel in panels]
    if mode == "distribute_x":
        _distribute(result, selected, "x")
    elif mode == "distribute_y":
        _distribute(result, selected, "y")
    else:
        _align_edges(result, selected, mode)
    return result
