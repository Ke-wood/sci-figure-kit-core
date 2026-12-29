"""Explicit layouts. Storage accepts incomplete edits, inference validates observations."""
import math

FORMATS = {
    "Long": (["Group","Response"], "第一列组名，第二列数值。每行一次观测。"),
    "Column": (["Control","Group A","Group B"], "每列一组。独立组允许不等长，配对时同一行必须属于同一实验单位。"),
    "Grouped": (["Factor A","Control","Treatment"], "首列为因素 A，其余列名为因素 B 的水平。重复填写 A 水平表示该行的各格各有一次观测。"),
    "ThreeWay": (["Factor A","Factor B","Factor C","Response"], "前三列是因素水平，末列是数值。每行一次独立观测，每格重复数相同。"),
    "XY": (["X","Y"], "每行一对 X、Y 数值。相同 X 可有多次观测。"),
    "GroupedMatrix": (["Sample","Group","Variable A","Variable B"], "首列唯一 ID，第二列组名（最多 8 组），后续为数值。组别仅用于 PCA 和聚类图展示。"),
    "Matrix": (["Row","Variable A","Variable B"], "首列为唯一样本 ID，后续列为数值变量。支持相关、回归、生存、ROC、聚类热图和 PCA。"),
    "Pairs": (["id","Before","After"], "每行一个实验单位。首列为唯一 ID，差值为第三列减第二列。"),
    "Intervals": (["label","estimate","low","high","interval"], "直接粘贴 Mod 导出的区间表。依次为标签、估计、下限、上限和区间定义。"),
    "SampleInfo": (["Sample","Group","Subject","Batch"], "前两列为 Sample 和 Group，每样本一行。Subject、Batch 可选。右侧可追加数值协变量列。点击 Analyze 关联表达矩阵。"),
    "Counts": (["Feature","Control:C1","Control:C2","Treated:T1","Treated:T2"], "原始整数计数。首列唯一特征 ID，其他列为样本 ID（关联 SampleInfo）或 组名:样本ID。首组为参照，每组至少两个独立生物学重复。"),
    "LogExpression": (["Feature","Control:C1","Control:C2","Treated:T1","Treated:T2"], "已标准化的 log2 表达值。列名为样本 ID（关联 SampleInfo）或 组名:样本ID，首组为参照。"),
    "Volcano": (["Feature","log2FC","p","SE"], "完整差异结果。原始 p，不填校正值。SE 可留空。"),
    "Forest": (["Study","Effect","SE"], "独立研究、同尺度效应和标准误。比值先转对数尺度。"),
    "Enrichment": (["Term","Hits","Selected","SetSize","Background"], "集合、命中数、入选总数、集合大小、背景总数。保留零命中项。"),
}
EXPRESSION_FORMATS = {"Counts","LogExpression"}
EVIDENCE_FORMATS = EXPRESSION_FORMATS | {"Volcano","Forest","Enrichment"}
WIDE = {"SampleInfo","Column","Grouped","Matrix","GroupedMatrix"} | EVIDENCE_FORMATS


def row_limit(kind):
    return 30000 if kind in EXPRESSION_FORMATS else 5000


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
            (kind=="GroupedMatrix" and len(cols)<4) or
            (kind not in WIDE and len(cols) != len(FORMATS[kind][0])) or
            any(not isinstance(c,str) or not c.strip() or c != c.strip() or
                not c.isprintable() or len(c)>100 for c in cols) or
            len({c.casefold() for c in cols}) != len(cols)):
        raise ValueError("列名应唯一且非空，限 2 至 64 列。Long 和 XY 固定两列。")
    limit = row_limit(kind)
    if not isinstance(rows,list) or not 1 <= len(rows) <= limit:
        raise ValueError(f"每张表支持 1 至 {limit} 行")
    if any(not isinstance(r,list) or len(r)!=len(cols) or
           not all(isinstance(c,str) for c in r) for r in rows):
        raise ValueError("数据与列数不一致")


def observations(table, paired=False, allow_missing=False):
    check_grid(table)
    kind, cols = layout(table), headers(table)
    if kind=="SampleInfo":
        raise ValueError("样本信息表通过 Counts 或 LogExpression 的 Analyze 关联")
    if kind == "Intervals" and [v.casefold() for v in cols]!=FORMATS[kind][0]:
        raise ValueError("区间表列名和顺序须为 label, estimate, low, high, interval")
    if paired and kind not in ("Column","Pairs"):
        raise ValueError("按行配对仅适用于 Column 表")
    result, seen = [], set()
    for i, row in enumerate(table["rows"],1):
        cells = [v.strip() for v in row]
        if not any(cells):
            continue
        if kind in EVIDENCE_FORMATS:
            result.append(cells)
            continue
        if kind=="ThreeWay":
            if not all(cells):
                raise ValueError(f"第 {i} 行因素水平或响应缺失")
            try:
                value = float(cells[-1])
                if not math.isfinite(value) or abs(value)>1e100 or 0<abs(value)<1e-100:
                    raise ValueError
            except ValueError:
                raise ValueError(f"第 {i} 行响应值无效") from None
            result.append(cells)
            continue
        if kind in ("Pairs","Intervals"):
            if not all(cells) or cells[0] in seen:
                raise ValueError(f"第 {i} 行不完整或标签重复")
            seen.add(cells[0])
            try:
                values = list(map(float,cells[1:3 if kind=="Pairs" else 4]))
                if kind=="Pairs" and not all(map(math.isfinite,values)):
                    raise ValueError
                if kind=="Intervals":
                    point,lo,hi = values
                    if (not lo <= point <= hi or not math.isfinite(lo) or
                            not math.isfinite(hi) and not cells[4].startswith("Conditional OR,")):
                        raise ValueError
            except ValueError:
                raise ValueError(f"第 {i} 行数值或区间顺序无效") from None
            result.append(cells)
            continue
        if kind != "Column" and (not cells[0] or not any(cells[1:])):
            raise ValueError(f"第 {i} 行不完整")
        if kind in ("Matrix","GroupedMatrix"):
            if kind=="GroupedMatrix" and not cells[1]:
                raise ValueError(f"第 {i} 行缺少组名")
            if cells[0] in seen:
                raise ValueError(f"第 {i} 行的行标签重复")
            seen.add(cells[0])
        for j,v in enumerate(cells):
            if kind=="GroupedMatrix" and j==1:
                continue
            if j == 0 and kind not in ("XY","Column"):
                continue
            if not v and kind == "Column" and (not paired or allow_missing):
                continue
            try:
                number = float(v)
                if not math.isfinite(number) or abs(number)>1e100 or 0<abs(number)<1e-100:
                    raise ValueError
            except ValueError:
                raise ValueError(f"第 {i} 行 {cols[j]} 需要有效数字，不能缺失") from None
            if kind == "Grouped":
                result.append([cells[0],cols[j],v])
            elif kind in ("Column","Matrix","GroupedMatrix"):
                result.append([cols[j],v]+([str(i)] if paired else []))
        if kind in ("Long","XY"):
            result.append(cells)
    if not result:
        raise ValueError("请在数据表中输入观测")
    return result


def descriptive(table):
    if layout(table) in ("XY","Pairs","Intervals","ThreeWay","GroupedMatrix") or layout(table) in EVIDENCE_FORMATS:
        raise ValueError("当前表请通过 Analyze 选择相应方法")
    rows = observations(table)
    if layout(table) == "Grouped":
        import json
        return [[json.dumps([a,b],ensure_ascii=False),v] for a,b,v in rows]
    return rows
