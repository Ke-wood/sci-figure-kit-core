"""Viewport fitting, panning, and pointer-anchored zoom geometry."""

import math


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} 必须是有限数")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} 必须是有限数") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} 必须是有限数")
    return number


def _positive(value, name):
    number = _finite(value, name)
    if number <= 0.0:
        raise ValueError(f"{name} 必须是正数")
    return number


def _fitted_size(vw, vh, iw, ih, zoom):
    width_scale = vw / iw
    height_scale = vh / ih
    if width_scale <= height_scale:
        return vw * zoom, ih * width_scale * zoom
    return iw * height_scale * zoom, vh * zoom


def _constrained_origin(viewport, size, origin):
    if size <= viewport:
        return (viewport - size) / 2.0
    return min(max(origin, viewport - size), 0.0)


def _rect(vw, vh, iw, ih, zoom, dx, dy):
    width, height = _fitted_size(vw, vh, iw, ih, zoom)
    x = _constrained_origin(vw, width, (vw - width) / 2.0 + dx)
    y = _constrained_origin(vh, height, (vh - height) / 2.0 + dy)
    return x, y, width, height


def view_rect(vw, vh, iw, ih, zoom, dx, dy):
    """Return the displayed image rectangle in viewport pixels.

    The image is fitted into the viewport while preserving its aspect ratio,
    then scaled by ``zoom``. ``dx`` and ``dy`` offset the centered image in
    pixels. An axis that fits within the viewport remains centered; an
    overflowing axis is constrained so the image never exposes extra space.
    """
    vw = _positive(vw, "视口宽度 vw")
    vh = _positive(vh, "视口高度 vh")
    iw = _positive(iw, "图像宽度 iw")
    ih = _positive(ih, "图像高度 ih")
    zoom = _positive(zoom, "倍率 zoom")
    dx = _finite(dx, "横向偏移 dx")
    dy = _finite(dy, "纵向偏移 dy")
    return _rect(vw, vh, iw, ih, zoom, dx, dy)


def zoom_at(vw, vh, iw, ih, zoom, dx, dy, new_zoom, px, py):
    """Return offsets that keep the image point under ``(px, py)`` fixed.

    The pointer anchor is applied before the same viewport boundary
    constraints used by :func:`view_rect`. If an axis does not exceed the
    viewport after zooming, its returned offset is zero so that axis stays
    centered.
    """
    vw = _positive(vw, "视口宽度 vw")
    vh = _positive(vh, "视口高度 vh")
    iw = _positive(iw, "图像宽度 iw")
    ih = _positive(ih, "图像高度 ih")
    zoom = _positive(zoom, "倍率 zoom")
    dx = _finite(dx, "横向偏移 dx")
    dy = _finite(dy, "纵向偏移 dy")
    new_zoom = _positive(new_zoom, "新倍率 new_zoom")
    px = _finite(px, "指针横坐标 px")
    py = _finite(py, "指针纵坐标 py")

    x, y, width, height = _rect(vw, vh, iw, ih, zoom, dx, dy)
    new_width, new_height = _fitted_size(vw, vh, iw, ih, new_zoom)

    u = (px - x) / width
    v = (py - y) / height
    new_x = _constrained_origin(vw, new_width, px - u * new_width)
    new_y = _constrained_origin(vh, new_height, py - v * new_height)

    new_dx = 0.0
    if new_width > vw:
        new_dx = new_x - (vw - new_width) / 2.0
    new_dy = 0.0
    if new_height > vh:
        new_dy = new_y - (vh - new_height) / 2.0
    return new_dx, new_dy
