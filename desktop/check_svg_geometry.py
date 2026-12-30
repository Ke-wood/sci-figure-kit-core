"""Standalone checks for the SVG geometry adapter; no Qt dependency."""

import math
from pathlib import Path
import sys

from matplotlib.path import Path as MplPath

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from svg_geometry import MAX_PATH_LENGTH, geometry


def expect_value_error(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def bounds(path):
    extent = path.get_extents()
    return extent.x0, extent.y0, extent.x1, extent.y1


def assert_bounds(path, expected):
    actual = bounds(path)
    assert all(math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-9) for a, b in zip(actual, expected)), (
        actual,
        expected,
    )


def check_paths():
    path = geometry(
        "path",
        {
            "d": (
                "M0 0 L10 0 Q15 5 10 10 T0 10 "
                "C-2 8 -2 2 0 0 Z "
                "m20 20 l5 0 a5 3 30 0 1 5 5 s-5 5 -10 0 z"
            )
        },
    )
    assert isinstance(path, MplPath)
    assert path.codes[0] == MplPath.MOVETO
    assert MplPath.LINETO in path.codes
    assert MplPath.CURVE3 in path.codes
    assert MplPath.CURVE4 in path.codes
    assert list(path.codes).count(MplPath.MOVETO) == 2
    assert list(path.codes).count(MplPath.CLOSEPOLY) == 2
    assert all(math.isfinite(value) for value in path.vertices.flat)

    relative_closed = geometry("path", {"d": "m1 2 h4 v3 h-4 z"})
    assert list(relative_closed.codes) == [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.LINETO,
        MplPath.CLOSEPOLY,
    ]
    assert_bounds(relative_closed, (1, 2, 5, 5))

    assert len(geometry("path", {"d": ""}).vertices) == 0
    assert len(geometry("path", {}).vertices) == 0


def check_shapes():
    rect = geometry("rect", {"x": "10px", "y": "20", "width": "30px", "height": "40"})
    assert_bounds(rect, (10, 20, 40, 60))
    assert list(rect.codes).count(MplPath.CLOSEPOLY) == 1

    rounded = geometry(
        "rect",
        {"width": "20", "height": "10px", "rx": "30px", "ry": "8px"},
    )
    assert_bounds(rounded, (0, 0, 20, 10))
    assert list(rounded.codes).count(MplPath.CURVE4) == 12

    mirrored = geometry("rect", {"width": "20", "height": "10", "rx": "3"})
    assert list(mirrored.codes).count(MplPath.CURVE4) == 12
    mirrored_ry = geometry("rect", {"width": "20", "height": "10", "ry": "3"})
    assert list(mirrored_ry.codes).count(MplPath.CURVE4) == 12

    circle = geometry("circle", {"cx": "-5px", "cy": "2", "r": "4px"})
    assert_bounds(circle, (-9, -2, -1, 6))
    assert list(circle.codes).count(MplPath.CURVE4) == 12

    ellipse = geometry("ellipse", {"cx": "5", "cy": "-2", "rx": "8px", "ry": "3"})
    assert_bounds(ellipse, (-3, -5, 13, 1))

    line = geometry("line", {"x2": "10px", "y2": "-5"})
    assert list(line.codes) == [MplPath.MOVETO, MplPath.LINETO]
    assert_bounds(line, (0, -5, 10, 0))

    polyline = geometry("polyline", {"points": "0,0 4 0 4,3"})
    assert list(polyline.codes) == [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.LINETO,
    ]
    polygon = geometry("polygon", {"points": "-1,-1 2,-1 2,2"})
    assert list(polygon.codes)[-1] == MplPath.CLOSEPOLY
    assert_bounds(polygon, (-1, -1, 2, 2))

    namespaced = geometry(
        "{http://www.w3.org/2000/svg}line",
        {"x1": "1", "y1": "2", "x2": "3", "y2": "4"},
    )
    assert_bounds(namespaced, (1, 2, 3, 4))

    ignored = geometry(
        "line",
        {
            "x2": "6",
            "transform": "translate(100 100) scale(2)",
            "style": "stroke:red",
            "fill": "blue",
        },
    )
    assert_bounds(ignored, (0, 0, 6, 0))

    zero = geometry("rect", {"width": "0", "height": "10"})
    zero_circle = geometry("circle", {"r": "0"})
    assert isinstance(zero, MplPath) and isinstance(zero_circle, MplPath)


def check_rejections():
    for call in (
        lambda: geometry("text", {}),
        lambda: geometry("rect", {}),
        lambda: geometry("rect", {"width": "10"}),
        lambda: geometry("circle", {}),
        lambda: geometry("ellipse", {"rx": "2"}),
        lambda: geometry("path", {"d": []}),
        lambda: geometry("line", "not-a-mapping"),
        lambda: geometry("rect", {"width": "-1", "height": "2"}),
        lambda: geometry("rect", {"width": "1", "height": "-2"}),
        lambda: geometry("rect", {"width": "1", "height": "2", "rx": "-1"}),
        lambda: geometry("circle", {"r": "-1"}),
        lambda: geometry("ellipse", {"rx": "-1", "ry": "2"}),
        lambda: geometry("rect", {"width": "1pt", "height": "2"}),
        lambda: geometry("rect", {"width": "1%", "height": "2"}),
        lambda: geometry("rect", {"width": "10 px", "height": "2"}),
        lambda: geometry("rect", {"width": "nan", "height": "2"}),
        lambda: geometry("circle", {"r": "inf"}),
        lambda: geometry("line", {"x1": "1e999"}),
        lambda: geometry("line", {"x1": "1e20"}),
        lambda: geometry("path", {"d": "L0 0"}),
        lambda: geometry("path", {"d": "M0 0 L"}),
        lambda: geometry("path", {"d": "M0 0 X1 1"}),
        lambda: geometry("path", {"d": "M0 0 L1 1px"}),
        lambda: geometry("path", {"d": "M0 nan"}),
        lambda: geometry("path", {"d": "M0 1e999"}),
        lambda: geometry("path", {"d": "M0 0 A1 1 0 2 0 2 2"}),
        lambda: geometry("path", {"d": "M0 0,,"}),
        lambda: geometry("polyline", {"points": "0,0 1"}),
        lambda: geometry("polygon", {"points": "0,0px 1,1"}),
        lambda: geometry("polygon", {"points": "0,0 abc"}),
        lambda: geometry("path", {"d": "M0 0 " + "L1 1 " * (MAX_PATH_LENGTH + 1)}),
    ):
        expect_value_error(call)


def main():
    check_paths()
    check_shapes()
    check_rejections()
    assert "PySide6" not in sys.modules
    print("svg geometry OK")


if __name__ == "__main__":
    main()
