"""Axis validation and value calculation without Qt or matplotlib imports."""
import math


FIELDS = frozenset(("min", "max", "step"))
LIMIT = 1e100
MAX_TICKS = 60


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def validate_axis(spec, log=False):
    if not isinstance(spec, dict):
        raise ValueError("轴范围参数必须是字典")
    if any(key not in FIELDS for key in spec):
        raise ValueError("轴范围参数只能包含 min、max 和 step")
    for key, value in spec.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} 必须是数字")
        if not _is_finite_number(value) or abs(value) > LIMIT:
            raise ValueError(f"{key} 必须是绝对值不超过 1e100 的有限数字")
    if log and "step" in spec:
        raise ValueError("对数轴不允许指定步长")
    if log and any(spec[key] <= 0 for key in ("min", "max") if key in spec):
        raise ValueError("对数轴范围必须为正数")
    if "min" in spec and "max" in spec and spec["min"] >= spec["max"]:
        raise ValueError("最小值必须小于最大值")
    if "step" in spec and spec["step"] <= 0:
        raise ValueError("步长必须为正数")


def axis_values(spec, lo, hi, log=False):
    validate_axis(spec, log)
    for label, value in (("下界", lo), ("上界", hi)):
        if not _is_finite_number(value):
            raise ValueError(f"坐标轴{label}必须是有限数字")
    if lo >= hi:
        raise ValueError("坐标轴下界必须小于上界")

    low = spec.get("min", lo)
    high = spec.get("max", hi)
    if low >= high:
        raise ValueError("最终下界必须小于上界")
    if log and (low <= 0 or high <= 0):
        raise ValueError("对数轴范围必须为正数")

    step = spec.get("step")
    if step is None:
        return low, high, None

    ticks = []
    for i in range(MAX_TICKS+1):
        current = low + i*step
        if current > high:
            if current-high > step*1e-10:
                break
            current = high
        if ticks and current <= ticks[-1]:
            raise ValueError("刻度间距过小，请增大间距")
        if i==MAX_TICKS:
            raise ValueError("主刻度超过 60 个，请增大间距")
        ticks.append(current)
        if current==high:
            break
    return low, high, ticks


def _axis_scale(ax, which):
    getter = getattr(ax, f"get_{which}scale", None)
    if callable(getter):
        return getter()
    axis = getattr(ax, f"{which}axis", None)
    getter = getattr(axis, "get_scale", None)
    return getter() if callable(getter) else "linear"


def apply_axis(ax, which, spec):
    if which not in ("x", "y"):
        raise ValueError("轴方向只能是 x 或 y")
    getter = getattr(ax, f"get_{which}lim", None)
    setter = getattr(ax, f"set_{which}lim", None)
    tick_setter = getattr(ax, f"set_{which}ticks", None)
    if not callable(getter) or not callable(setter):
        raise ValueError("坐标轴对象不支持该轴")

    raw_lo, raw_hi = getter()
    inverted = raw_lo > raw_hi
    lo, hi = (raw_hi, raw_lo) if inverted else (raw_lo, raw_hi)
    low, high, ticks = axis_values(spec, lo, hi, _axis_scale(ax, which) == "log")
    if ticks is not None and not callable(tick_setter):
        raise ValueError("坐标轴对象不支持设置刻度")

    setter(high, low) if inverted else setter(low, high)
    if ticks is not None:
        tick_setter(ticks)
    return low > lo or high < hi
