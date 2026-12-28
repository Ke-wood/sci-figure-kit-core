"""Built-in multi-panel layout presets in millimetres without UI imports."""

import math
from collections import OrderedDict

from layout_model import MAX_PANELS, MIN_PANEL_HEIGHT, MIN_PANEL_WIDTH
from publication_spec import FIELD_RANGES


PRESETS = OrderedDict((
    ("single", "单栏"),
    ("double", "双栏"),
    ("hero", "主图三格"),
    ("quad", "四宫格"),
    ("six", "六宫格"),
))

_PAGE_MARGIN = 4.0
_PANEL_HEIGHT_RATIO = 0.75
_SINGLE_WIDTH = 85.0
_DOUBLE_WIDTH = 180.0
_FIXED_COUNTS = {"hero": 3, "quad": 4, "six": 6}


def _validate_gap(gap):
    if isinstance(gap, bool) or not isinstance(gap, (int, float)):
        raise ValueError("间距 gap 必须是非负有限数字，单位为 mm")
    try:
        value = float(gap)
    except (OverflowError, ValueError):
        raise ValueError("间距 gap 必须是非负有限数字，单位为 mm") from None
    if not math.isfinite(value) or value < 0:
        raise ValueError("间距 gap 必须是非负有限数字，单位为 mm")
    return value


def _panel_graphs(item):
    if not isinstance(item, dict):
        raise ValueError("版面配置必须是字典")
    if "panels" not in item:
        raise ValueError("版面配置缺少 panels 字段")
    panels = item["panels"]
    if not isinstance(panels, list):
        raise ValueError("panels 必须是列表")
    if len(panels) > MAX_PANELS:
        raise ValueError("版面最多只能包含 24 张分图")

    graphs = []
    for index, panel in enumerate(panels):
        if not isinstance(panel, dict):
            raise ValueError(f"第 {index + 1} 张分图必须是字典")
        if "graph" not in panel:
            raise ValueError(f"第 {index + 1} 张分图缺少 graph 引用")
        graphs.append(panel["graph"])
    return graphs


def _validate_page(width, height):
    min_width, max_width = FIELD_RANGES["width_mm"]
    min_height, max_height = FIELD_RANGES["height_mm"]
    if not min_width <= width <= max_width:
        raise ValueError(
            f"版面宽度 {width:g} mm 必须在 {min_width} 到 {max_width} mm 之间"
        )
    if not min_height <= height <= max_height:
        if height > max_height:
            raise ValueError(
                f"分图过多或间距过大，版面高度 {height:g} mm "
                f"超过 {max_height} mm，无法排布"
            )
        raise ValueError(
            f"版面高度 {height:g} mm 小于 {min_height} mm，无法排布"
        )


def _validate_cell(panel_width, panel_height):
    if panel_width < MIN_PANEL_WIDTH or panel_height < MIN_PANEL_HEIGHT:
        raise ValueError(
            "版面尺寸或间距无法容纳至少 30 × 25 mm 的分图，无法排布"
        )


def _page_height(rows, row_height, gap):
    return 2 * _PAGE_MARGIN + rows * row_height + (rows - 1) * gap


def _panel(graph, x, y, width, height):
    return {
        "graph": graph,
        "x": float(x),
        "y": float(y),
        "w": float(width),
        "h": float(height),
    }


def _grid_layout(graphs, width, columns, gap):
    usable_width = width - 2 * _PAGE_MARGIN
    panel_width = (
        usable_width - (columns - 1) * gap
    ) / columns
    panel_height = panel_width * _PANEL_HEIGHT_RATIO
    _validate_cell(panel_width, panel_height)

    rows = max(1, math.ceil(len(graphs) / columns))
    height = _page_height(rows, panel_height, gap)
    _validate_page(width, height)

    panels = []
    for index, graph in enumerate(graphs):
        row, column = divmod(index, columns)
        left = _PAGE_MARGIN + column * (panel_width + gap)
        top = _PAGE_MARGIN + row * (panel_height + gap)
        panels.append(_panel(
            graph,
            left,
            top,
            panel_width,
            panel_height,
        ))
    return {"width": width, "height": height, "panels": panels}


def _hero_layout(graphs, gap):
    width = _DOUBLE_WIDTH
    usable_width = width - 2 * _PAGE_MARGIN
    panel_width = (usable_width - gap) / 2
    panel_height = panel_width * _PANEL_HEIGHT_RATIO
    _validate_cell(panel_width, panel_height)

    height = _page_height(2, panel_height, gap)
    _validate_page(width, height)
    lower_top = _PAGE_MARGIN + panel_height + gap
    right_left = _PAGE_MARGIN + panel_width + gap
    panels = [
        _panel(
            graphs[0],
            _PAGE_MARGIN,
            _PAGE_MARGIN,
            usable_width,
            panel_height,
        ),
        _panel(
            graphs[1],
            _PAGE_MARGIN,
            lower_top,
            panel_width,
            panel_height,
        ),
        _panel(
            graphs[2],
            right_left,
            lower_top,
            panel_width,
            panel_height,
        ),
    ]
    return {"width": width, "height": height, "panels": panels}


def apply_preset(item, key, gap=4):
    """Return width, height and repositioned panels for one named preset."""
    if not isinstance(key, str) or key not in PRESETS:
        raise ValueError(f"不支持的版面预设：{key!r}")
    spacing = _validate_gap(gap)
    graphs = _panel_graphs(item)

    if key == "single":
        result = _grid_layout(graphs, _SINGLE_WIDTH, 1, spacing)
    elif key == "double":
        result = _grid_layout(graphs, _DOUBLE_WIDTH, 2, spacing)
    elif key == "hero":
        expected = _FIXED_COUNTS[key]
        if len(graphs) != expected:
            raise ValueError(
                f"预设“{PRESETS[key]}”仅适用于 {expected} 张分图，"
                f"当前为 {len(graphs)} 张，无法排布"
            )
        result = _hero_layout(graphs, spacing)
    else:
        expected = _FIXED_COUNTS[key]
        if len(graphs) != expected:
            raise ValueError(
                f"预设“{PRESETS[key]}”仅适用于 {expected} 张分图，"
                f"当前为 {len(graphs)} 张，无法排布"
            )
        columns = 2
        result = _grid_layout(graphs, _DOUBLE_WIDTH, columns, spacing)
    return result
