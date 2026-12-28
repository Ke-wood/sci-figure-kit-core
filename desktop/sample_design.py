"""Pure validation and alignment of an expression matrix with its metadata."""
import math
from sheet_formats import headers,layout


def validate_spec(spec):
    if (not isinstance(spec,dict) or set(spec)!={"sheet","weights"} or
            not isinstance(spec["sheet"],str) or not spec["sheet"] or
            not isinstance(spec["weights"],dict) or not 2<=len(spec["weights"])<=8):
        raise ValueError("请选择 SampleInfo 并定义 Contrast")
    weights = spec["weights"]
    if (any(not isinstance(k,str) or not k.strip() or len(k)>60 or not k.isprintable()
            or type(v) not in (int,float) or not -100<=v<=100 for k,v in weights.items())
            or abs(math.fsum(weights.values()))>1e-9 or min(weights.values())>=0 or max(weights.values())<=0):
        raise ValueError("Contrast 必须含正负权重、总和为零，每项绝对值不超过 100")


def align(columns,table):
    if not table or layout(table)!="SampleInfo":
        raise ValueError("缺少 SampleInfo 来源表")
    names = headers(table)
    if names[:2]!=["Sample","Group"]:
        raise ValueError("样本表前两列必须为 Sample 和 Group")
    records = {}
    for i,row in enumerate(table["rows"],1):
        cells = [s.strip() for s in row]
        if not any(cells):
            continue
        sample,group = cells[:2]
        if (not sample or not group or sample in records or ":" in sample+group or
                not sample.isprintable() or not group.isprintable() or len(group)>60):
            raise ValueError(f"样本表第 {i} 行需唯一 Sample、非空 Group，名称不能含冒号")
        records[sample] = dict(zip(names,cells))
    aligned = []
    for header in columns[1:]:
        group,sep,sample = header.partition(":")
        if not sep:
            sample = header
        if sample not in records:
            raise ValueError("SampleInfo 缺少样本 "+sample)
        if sep and group!=records[sample]["Group"]:
            raise ValueError("列名与样本表的组别冲突 · "+sample)
        aligned.append(records[sample])
    if len({row["Sample"] for row in aligned})!=len(aligned) or len(aligned)!=len(records):
        raise ValueError("存在重复表达列或额外样本，样本 ID 必须一一对应")
    groups = [row["Group"] for row in aligned]
    if not 2<=len(set(groups))<=8 or min(groups.count(g) for g in groups)<2:
        raise ValueError("需要 2–8 组，每组至少两个样本")
    return aligned


def design_request(columns,spec,table):
    validate_spec(spec)
    if not table or table["id"]!=spec["sheet"]:
        raise ValueError("请重新选择 SampleInfo")
    aligned = align(columns,table)
    if set(spec["weights"])!={r["Group"] for r in aligned}:
        raise ValueError("组别已变化，请重新设置 Contrast")
    return dict(samples=[[r["Sample"],r["Group"]] for r in aligned],weights=spec["weights"])


def formula(weights):
    return " ".join(f"{v:+.5g} × {name}" for name,v in weights.items() if v)
