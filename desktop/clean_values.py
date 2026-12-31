"""Pure cell cleanup for an inclusive rectangular selection."""

import re


_FULLWIDTH = str.maketrans("０１２３４５６７８９＋－．，％", "0123456789+-.,%")
_COMMA_DECIMAL = re.compile(
    r"(\s*)([+-]?)(\d*),(\d+)([eE][+-]?\d+)?(%?)(\s*)\Z"
)


def _decimal_point(value):
    match = _COMMA_DECIMAL.fullmatch(value)
    if not match:
        return value
    leading, sign, whole, fraction, exponent, percent, trailing = match.groups()
    if len(fraction) == 3 and whole.strip("0"):
        return value
    return f"{leading}{sign}{whole}.{fraction}{exponent or ''}{percent}{trailing}"


def clean(cols, rows, rect, trim=True, fullwidth=False, decimal=False, missing=()):
    """Return copied rows and row-major ``(row, column, old, new)`` changes."""
    try:
        top, left, bottom, right = rect
    except (TypeError, ValueError):
        raise ValueError("rect 必须为四个整数") from None
    if any(not isinstance(v, int) or isinstance(v, bool) for v in (top, left, bottom, right)):
        raise ValueError("rect 必须为四个整数")
    if not (0 <= top <= bottom < len(rows) and 0 <= left <= right < len(cols)):
        raise ValueError("选区超出表格范围")
    if any(len(rows[i]) != len(cols) for i in range(top, bottom + 1)):
        raise ValueError("数据与列数不一致")

    markers = {missing} if isinstance(missing, str) else set(missing)
    result = [list(row) for row in rows]
    changes = []
    for i in range(top, bottom + 1):
        for j in range(left, right + 1):
            old = rows[i][j]
            new = old.strip() if trim else old
            if new in markers:
                new = ""
            else:
                if fullwidth:
                    new = new.translate(_FULLWIDTH)
                if decimal:
                    new = _decimal_point(new)
                if new in markers:
                    new = ""
            if new != old:
                result[i][j] = new
                changes.append((i, j, old, new))
    return result, changes
