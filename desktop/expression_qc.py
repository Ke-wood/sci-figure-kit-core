"""Bind diagnostics to the same table, feature order and model as the saved fit."""
from sheet_formats import headers


def validate_qc(plan):
    info = plan.get("qc")
    if (set(plan)!={"method","annotation","interval","unit","qc"} or
            plan["annotation"]!="none" or plan["interval"]!="Descriptive" or plan["unit"]!="sample"
            or not isinstance(info,dict) or set(info)!={"upstream","top","direction","batch"}
            or not isinstance(info["upstream"],str) or not info["upstream"]
            or type(info["top"])!=int or not 2<=info["top"]<=150
            or info["direction"] not in ("Both","Up","Down") or not isinstance(info["batch"],dict)
            or len(info["batch"])>63
            or any(not isinstance(v,str) or not v.strip() or not v.isprintable() or len(v)>100
                   for pair in info["batch"].items() for v in pair)
            or len(set(info["batch"].values()))>8):
        raise ValueError("表达质量分析参数无效，请检查样本与批次标签")


def qc_request(table,plan,parent):
    if not parent or not parent.snapshot:
        raise ValueError("请先运行差异分析")
    samples = parent.tables["Samples"][1:]
    names = [s[0] for s in samples]
    if any(h not in (name,f"{group}:{name}") for h,(name,group,_) in zip(headers(table)[1:],samples,strict=True)):
        raise ValueError("样本顺序或组别与差异结果不一致")
    batch = plan["qc"]["batch"]
    if batch and set(batch)!=set(names):
        raise ValueError("每个样本都需要对应批次。无需注释时请清空批次列")
    features = parent.tables["Features"]
    cols = ["label","log2FC","q","status"]
    indices = [features[0].index(c) for c in cols]
    raw = ([v.strip() for v in row] for row in table["rows"] if any(v.strip() for v in row))
    rows = []
    for feature,row in zip(features[1:],raw,strict=True):
        fields = [feature[i] for i in indices]
        if fields[0]!=row[0] or len(row)!=len(samples)+1:
            raise ValueError("原始矩阵与分析特征不匹配")
        rows.append(fields+row[1:])
    summary = dict(parent.tables["Summary"][1:])
    return dict(plan=plan,columns=cols+headers(table)[1:],source_columns=headers(table),
                rows=rows,samples=samples,source_layout=table["layout"],source_name=table["name"],
                engine=summary["engine"],upstream_sha256=parent.snapshot["sha256"],
                contrast=summary["comparison"]+" vs "+summary["reference"])


def quality_report(r):
    s = r["summary"]
    samples = r["samples"]
    medians = [row[2] for row in r["distribution"]]
    pairs = [(v,samples[i][0],samples[j][0]) for i,row in enumerate(r["correlation"])
             for j,v in enumerate(row) if j<i]
    lowest,a,b = min(pairs)
    return "\n".join([
        "样本表达质量概览", "",
        f"{s['engine']} · {s['contrast']} · {len(samples)} 个样本",
        f"表达尺度为 {s['scale']}。",
        f"全部 {s['tested']} 个已检验特征的样本中位数范围为 {min(medians):.4g} 至 {max(medians):.4g}。",
        f"基于 {s['variable']} 个非常量特征，最低样本间 Pearson r 为 {lowest:.4f}（{a} 与 {b}）。",
        f"中心化 PCA 解释方差为 PC1 {s['PC1']:.2%}、PC2 {s['PC2']:.2%}。",
        f"热图筛选 {s['direction']} · BH q < 0.05，|log2FC| ≥ 1，共 {s['eligible']} 项，展示 {s['displayed']} 项。",
        "样本间差异可能来自实验分组或技术因素，不能仅据此排除样本。批次标签只作注释。",
        "请结合原始测序或仪器质量报告核对。完整样本统计见 Samples.csv，相关矩阵见 Correlation.csv。",
        "", "上游分析 SHA256 "+s["upstream_sha256"], ""
    ])


def qc_tables(r):
    ids = [s[0] for s in r["samples"]]
    a,b = r["row_order"],r["col_order"]
    batch = r.get("batch") or [""]*len(ids)
    out = {"Summary":[["Metric","Value"]]+[list(pair) for pair in r["summary"].items()],
           "Samples":[["Sample","Group","Batch","Factor","Effective library","Min","Q1","Median","Q3","Max","PC1","PC2"]]+
                     [[s[0],s[1],batch[i],s[2],r["library"][i],*r["distribution"][i],*r["scores"][i]]
                      for i,s in enumerate(r["samples"])],
           "Correlation":[["Sample",*ids]]+[[name,*row] for name,row in zip(ids,r["correlation"])],
           "Column order":[["Position","Sample","Group","Batch"]]+
                          [[i+1,ids[j],r["sample_groups"][j],batch[j]] for i,j in enumerate(b)]}
    if a:
        out["Expression"] = [["Feature","log2FC","q",*ids]]+[
            [gene,*effect,*row] for gene,effect,row in zip(r["genes"],r["effects"],r["values"])]
        out["Ordered Z"] = [["Feature",*[ids[j] for j in b]]]+[
            [r["genes"][i],*[r["z"][i][j] for j in b]] for i in a]
    return out
