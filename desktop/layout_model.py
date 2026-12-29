"""Multi-panel publication layout validation and placement without UI imports."""

import math

from page_style import EXTRAS,panel_height,validate as validate_page
from publication_spec import _validate_dimensions, pixel_size, validate_publication


REQUIRED_KEYS = frozenset((
    "width",
    "height",
    "dpi",
    "labels",
    "panels",
    "uniform",
))
METADATA_KEYS = frozenset(("id", "kind", "name", "annotations"))
PANEL_KEYS = frozenset(("graph", "x", "y", "w", "h"))
UNIFORM_KEYS = frozenset(("family", "font_pt", "stroke_pt", "theme"))
MIN_PANEL_WIDTH = 30.0
MIN_PANEL_HEIGHT = 25.0
MAX_PANELS = 24
TOLERANCE = 1e-9


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _validate_layout_base(item):
    if not isinstance(item, dict):
        raise ValueError("版面配置必须是字典")
    keys = set(item)
    missing = REQUIRED_KEYS - keys
    extra = keys - REQUIRED_KEYS - METADATA_KEYS
    if missing:
        raise ValueError("版面配置缺少必要字段：" + "、".join(sorted(missing)))
    if extra:
        raise ValueError("版面配置包含不允许的字段")

    width = item["width"]
    height = item["height"]
    _validate_dimensions(width, height)
    pixel_size(width, height, item["dpi"])

    if type(item["labels"]) is not bool:
        raise ValueError("labels 必须是布尔值")

    uniform = item["uniform"]
    if not isinstance(uniform, dict):
        raise ValueError("uniform 必须是字典")
    if any(key not in UNIFORM_KEYS|EXTRAS for key in uniform):
        raise ValueError("统一样式字段无效")
    if uniform.get("theme","color") not in ("color","muted","mono"):
        raise ValueError("版面主题无效")
    validate_page(uniform)
    validate_publication({k:v for k,v in uniform.items() if k in UNIFORM_KEYS-{"theme"}})

    panels = item["panels"]
    if not isinstance(panels, list):
        raise ValueError("panels 必须是列表")
    if len(panels) > MAX_PANELS:
        raise ValueError("版面最多只能包含 24 张分图")
    return width, height, panels


def _validate_panel_geometry(panel, width, height):
    if not isinstance(panel, dict):
        raise ValueError("每个分图必须是字典")
    if set(panel) != PANEL_KEYS:
        raise ValueError("每个分图只能包含 graph、x、y、w、h")
    for key in ("x", "y", "w", "h"):
        if not _is_finite_number(panel[key]):
            raise ValueError(f"分图坐标 {key} 必须是有限数字且不能为布尔值")

    x, y, panel_width, panel_height = (
        panel["x"],
        panel["y"],
        panel["w"],
        panel["h"],
    )
    if panel_width < MIN_PANEL_WIDTH or panel_height < MIN_PANEL_HEIGHT:
        raise ValueError("分图尺寸不能小于 30 × 25 mm")
    if (
        panel_width > width + TOLERANCE
        or panel_height > height + TOLERANCE
    ):
        raise ValueError("分图超出版面范围")
    if (
        x < 0
        or y < 0
        or x > width - panel_width + TOLERANCE
        or y > height - panel_height + TOLERANCE
    ):
        raise ValueError("分图超出版面范围")


def _validate_existing_panels(panels, width, height):
    for panel in panels:
        _validate_panel_geometry(panel, width, height)


def new_layout():
    """Return a fresh default layout object."""
    return {
        "width": 180.0,
        "height": 150.0,
        "dpi": 300,
        "labels": True,
        "panels": [],
        "uniform": {},
    }


def validate_layout(item, ids):
    """Validate a layout and ensure every panel references a graph object."""
    width, height, panels = _validate_layout_base(item)
    from layout_notes import validate_notes
    validate_notes(item)
    if not isinstance(ids, dict):
        raise ValueError("ids 必须是对象标识到类型的字典")
    _validate_existing_panels(panels, width, height)

    for panel in panels:
        if item["uniform"].get("legend"):
            if panel_height(item,panel)<MIN_PANEL_HEIGHT:
                raise ValueError("共享图例需要底部预留 12 mm，请调整分图高度或位置")
        graph = panel["graph"]
        try:
            kind = ids.get(graph)
        except TypeError:
            raise ValueError("分图的 graph 必须指向有效的图形对象") from None
        if kind != "graph":
            raise ValueError("分图的 graph 必须指向图形对象")
    from page_axes import validate
    validate(item)


def _overlaps(panel, left, top, width, height):
    return (
        min(panel["x"] + panel["w"], left + width)
        - max(panel["x"], left)
        > TOLERANCE
        and min(panel["y"] + panel["h"], top + height)
        - max(panel["y"], top)
        > TOLERANCE
    )


def _clamped_left(center, panel_width, page_width):
    half = panel_width / 2
    if center <= half:
        return 0.0
    if center >= page_width - half:
        return page_width - panel_width
    return center - half


def add_panel(item, graph, x=None, y=None):
    """Return a copied panel list with one graph added."""
    width, height, panels = _validate_layout_base(item)
    _validate_existing_panels(panels, width, height)
    if not isinstance(graph, str) or not graph:
        raise ValueError("graph 必须是非空的图形对象标识")
    if len(panels) >= MAX_PANELS:
        raise ValueError("版面最多只能包含 24 张分图")
    if (x is None) != (y is None):
        raise ValueError("x 和 y 必须同时提供或同时省略")

    panel_width = width / 2
    panel_height = height / 2
    if panel_width < MIN_PANEL_WIDTH or panel_height < MIN_PANEL_HEIGHT:
        raise ValueError(
            "版面尺寸过小，无法按两列两行放置 30 × 25 mm 的分图"
        )

    if x is None:
        position = None
        for row in range(2):
            for column in range(2):
                left = column * panel_width
                top = row * panel_height
                if not any(
                    _overlaps(panel, left, top, panel_width, panel_height)
                    for panel in panels
                ):
                    position = (left, top)
                    break
            if position is not None:
                break
        if position is None:
            raise ValueError(
                "默认两列两行已无空位，请手动指定中心点或改用网格排布"
            )
        left, top = position
    else:
        if not _is_finite_number(x) or not _is_finite_number(y):
            raise ValueError("x 和 y 必须是有限数字且不能为布尔值")
        left = _clamped_left(x, panel_width, width)
        top = _clamped_left(y, panel_height, height)

    result = [dict(panel) for panel in panels]
    result.append({
        "graph": graph,
        "x": float(left),
        "y": float(top),
        "w": float(panel_width),
        "h": float(panel_height),
    })
    return result


def grid_panels(item, columns):
    """Return panels evenly arranged in the requested number of columns."""
    width, height, panels = _validate_layout_base(item)
    _validate_existing_panels(panels, width, height)
    if isinstance(columns, bool) or not isinstance(columns, int) or columns < 1:
        raise ValueError("columns 必须是正整数")
    if not panels:
        return []

    rows = (len(panels) + columns - 1) // columns
    if (
        columns * MIN_PANEL_WIDTH > width + TOLERANCE
        or rows * MIN_PANEL_HEIGHT > height + TOLERANCE
    ):
        raise ValueError(
            "版面尺寸过小，排布后的分图不足 30 × 25 mm，请增大版面或减少列数"
        )

    panel_width = width / columns
    panel_height = height / rows
    result = []
    for index, panel in enumerate(panels):
        row, column = divmod(index, columns)
        result.append({
            "graph": panel["graph"],
            "x": column * panel_width,
            "y": row * panel_height,
            "w": panel_width,
            "h": panel_height,
        })
    return result
