"""Explicit layouts. Storage accepts incomplete edits, inference validates observations."""
import math

FORMATS = {
    "Long": (["Group","Response"], "第一列组名，第二列数值。每行一次观测。"),
    "Column": (["Control","Group A","Group B"], "每列一组。独立组允许不等长，配对时同一行必须属于同一实验单位。"),
    "Grouped": (["Factor A","Control","Treatment"], "首列为因素 A，其余列名为因素 B 的水平。重复填写 A 水平表示该行的各格各有一次观测。"),
    "XY": (["X","Y"], "每行一对 X、Y 数值。相同 X 可有多次观测。"),
    "Matrix": (["Row","Variable A","Variable B"], "首列为唯一行标签。其余各列为变量，支持逐列描述统计。"),
}
WIDE = {"Column","Grouped","Matrix"}


def layout(table):
    return table.get("layout","Long")


def headers(table):
    return table.get("headers",FORMATS[layout(table)][0])


def check_grid(table):
    kind = layout(table)
    if kind not in tuple(FORMATS):
        raise ValueError("表格类型无效")
    cols, rows = headers(table), table["rows"]
    if (not isinstance(cols,list) or not 2 <= len(cols) <= 64 or
            (kind not in WIDE and len(cols) != 2) or
            any(not isinstance(c,str) or not c.strip() or c != c.strip() or
                not c.isprintable() or len(c)>100 for c in cols) or
            len({c.casefold() for c in cols}) != len(cols)):
        raise ValueError("列名应唯一且非空，限 2 至 64 列。Long 和 XY 固定两列。")
    if not isinstance(rows,list) or not 1 <= len(rows) <= 5000:
        raise ValueError("每张表支持 1 至 5000 行")
    if any(not isinstance(r,list) or len(r)!=len(cols) or
           not all(isinstance(c,str) for c in r) for r in rows):
        raise ValueError("数据与列数不一致")


def observations(table, paired=False):
    check_grid(table)
    kind, cols = layout(table), headers(table)
    if paired and kind != "Column":
        raise ValueError("按行配对仅适用于 Column 表")
    result, seen = [], set()
    for i, row in enumerate(table["rows"],1):
        cells = [v.strip() for v in row]
        if not any(cells):
            continue
        if kind != "Column" and (not cells[0] or not any(cells[1:])):
            raise ValueError(f"第 {i} 行不完整")
        if kind == "Matrix":
            if cells[0] in seen:
                raise ValueError(f"第 {i} 行的行标签重复")
            seen.add(cells[0])
        for j,v in enumerate(cells):
            if j == 0 and kind not in ("XY","Column"):
                continue
            if not v and kind == "Column" and not paired:
                continue
            try:
                number = float(v)
                if not math.isfinite(number) or abs(number)>1e100 or 0<abs(number)<1e-100:
                    raise ValueError
            except ValueError:
                raise ValueError(f"第 {i} 行 {cols[j]} 需要有效数字，不能缺失") from None
            if kind == "Grouped":
                result.append([cells[0],cols[j],v])
            elif kind in ("Column","Matrix"):
                result.append([cols[j],v]+([str(i)] if paired else []))
        if kind in ("Long","XY"):
            result.append(cells)
    if not result:
        raise ValueError("请在数据表中输入观测")
    return result


def descriptive(table):
    if layout(table) == "XY":
        raise ValueError("XY 表请通过 Analyze 选择数值模型")
    rows = observations(table)
    if layout(table) == "Grouped":
        import json
        return [[json.dumps([a,b],ensure_ascii=False),v] for a,b,v in rows]
    return rows
