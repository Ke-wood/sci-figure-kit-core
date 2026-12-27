"""Statistical plans contain only validated data, never paths or commands."""
from sheet_formats import observations, layout, headers

METHODS = {
    "describe": ("Descriptive statistics", ("Long","Column","Grouped","Matrix"), "逐组描述。Matrix 按列汇总，Grouped 按格汇总。"),
    "welch": ("Welch’s t test · Holm", ("Long","Column"), "独立观测，组间两两双侧比较，Holm 校正。"),
    "oneway": ("One-way ANOVA", ("Long","Column"), "独立组、近似正态且方差齐。仅进行总体 F 检验。"),
    "paired": ("Paired t test · Holm", ("Column",), "同一行必须是同一实验单位，所有条件完整。两列或多列两两配对，假定差值近似正态。"),
    "factorial": ("Two-way ANOVA", ("Grouped",), "完整平衡的固定效应设计，每格至少两个独立重复。三个 F 检验未校正。"),
    "fit": ("Simple linear regression", ("XY",), "单系列普通最小二乘。检查线性、残差独立性和等方差，阴影为均值逐点 95% CI。"),
    "dose": ("Dose-response · LL.4", ("XY",), "单系列，至少五个不同正剂量。需要 R 与 drc，阴影为均值逐点 95% CI。"),
    "welch_anova": ("Welch’s ANOVA", ("Long","Column"), "独立组、近似正态，可不等方差。每组至少两个观测且方差非零。"),
    "kruskal": ("Kruskal–Wallis test", ("Long","Column"), "独立组秩检验，P 值为卡方近似。仅在分布形状相似时解释为位置差异。"),
    "wilcoxon": ("Wilcoxon signed-rank test", ("Column",), "恰好两列完整配对，假定差值分布对称。双侧检验，零差值不参与排名。"),
    "friedman": ("Friedman test", ("Column",), "同一行对应同一实验单位，至少三个条件。P 值为卡方近似。"),
}
MATCHED = ("paired","wilcoxon","friedman")
RANK = ("kruskal","wilcoxon","friedman")
COMPARE = ("welch","paired")
ADJUST = ("Holm","Bonferroni","Benjamini–Hochberg")


def validate_plan(plan):
    if (not isinstance(plan,dict) or set(plan)!={"method","unit","annotation","interval"}
            or plan["method"] not in tuple(METHODS)[1:] or
            plan["annotation"] not in ("none","letters","brackets") or
            plan["interval"] not in ("SD","SEM","95% CI","IQR") or
            not isinstance(plan["unit"],str) or not plan["unit"].strip()
            or len(plan["unit"])>100 or not plan["unit"].isprintable()):
        raise ValueError("无效的分析方法或实验单位")
    if (plan["method"] in RANK)!=(plan["interval"]=="IQR"):
        raise ValueError("秩检验使用中位数和四分位区间")
    if plan["method"] not in COMPARE and plan["annotation"]!="none":
        raise ValueError("当前方法不提供两两显著性标注")
    if plan["method"] in ("fit","dose") and plan["interval"]!="95% CI":
        raise ValueError("拟合使用 95% CI")


def prepare_input(table, plan):
    validate_plan(plan)
    method = plan["method"]
    if layout(table) not in METHODS[method][1]:
        raise ValueError("当前表格结构与分析方法不匹配，请更改来源")
    paired = method in MATCHED
    if method=="wilcoxon" and len(headers(table))!=2:
        raise ValueError("Wilcoxon 需要两列配对观测")
    if method=="friedman" and len(headers(table))<3:
        raise ValueError("Friedman 需要至少三列配对观测")
    rows = observations(table,paired)
    if layout(table)=="Column" and len({r[0] for r in rows})!=len(table["headers"]):
        raise ValueError("存在整列空白，请移除未使用的列")
    if method=="factorial":
        cols = ["Factor A","Factor B","Response"]
    elif method in ("dose","fit"):
        cols = ["X","Y"]
    else:
        cols = ["Group","Response"] + (["Subject"] if paired else [])
    return dict(columns=cols,rows=rows,plan=plan,source_layout=layout(table),
                source_columns=headers(table),source_name=table.get("name",""))
