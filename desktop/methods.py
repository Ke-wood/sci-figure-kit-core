"""Statistical plans contain only validated data, never paths or commands."""
from pathways import PATHWAYS,validate_pathway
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
    "games": ("Welch’s ANOVA + Games–Howell", ("Long","Column"), "2–6 个独立组，可不等方差。每组至少两次观测且方差非零。组均值为逐组 t 区间，差值为全组对多重比较区间。"),
    "tukey": ("One-way ANOVA + Tukey HSD", ("Long","Column"), "2–6 个独立组，近似正态且方差齐。每组至少两次观测且方差非零。样本数不等时使用 Tukey–Kramer。"),
    "pair_py": ("Paired t-test · Python", ("Column","Pairs"), "两个条件，差值为后一列减前一列。双侧检验，要求差值近似正态。"),
    "pair_r": ("Paired t-test · R", ("Column","Pairs"), "使用本机 R。后一列减前一列，双侧检验，要求差值近似正态。"),
    "intervals": ("Interval plot · Mod results", ("Intervals",), "按原表显示区间。每张图 1–16 行，同一单位和区间定义。网络阈值范围不代表置信区间。"),
    "two_post": ("Two-way ANOVA + simple effects · Holm", ("Grouped",), "独立平衡，每格至少两次重复，同方差。比较其余因素固定的组合，全体比较 Holm 校正。"),
    "three": ("Three-way ANOVA + simple effects · Holm", ("ThreeWay",), "完整平衡，同方差。检验三个主效应、所有交互及固定另外两因素的简单效应。"),
    "rm": ("Repeated-measures ANOVA · GG + Holm", ("Column",), "每行一名独立受试者，2–8 个完整条件。报告 Greenhouse–Geisser 校正及配对比较。"),
    "mixed": ("Linear mixed model · REML + Holm", ("Column",), "每行一名受试者，条件固定、受试者随机截距。可留空缺测，假定 MAR。渐近 Wald 检验，小样本谨慎。"),
    "partial": ("Partial correlation · Pearson", ("Matrix",), "指定 Y、X 和控制变量，残差相关、双侧 t 检验与 Fisher z 近似区间。"),
    "ols": ("Multiple linear regression", ("Matrix",), "线性、同方差正态误差。逐点均值 CI 与新个体预测区间，其他变量固定于均值。"),
    "logistic": ("Binary logistic regression", ("Matrix",), "结局编码为 0/1，1 为事件。报告 OR、Wald 区间及条件概率置信带。"),
    "km": ("Kaplan–Meier · Log-rank", ("Matrix",), "右删失，时间 > 0。事件为 1，删失为 0。可选一个数值分组列。"),
    "cox": ("Cox proportional hazards", ("Matrix",), "右删失，事件为 1，删失为 0。独立删失、比例风险，Efron 处理并列时间。"),
    "roc": ("ROC · AUC · paired DeLong", ("Matrix",), "真值 0/1，1 为阳性，分数越高越阳性。应使用独立验证分数，样本最佳阈值需外部验证。"),
    "pearson": ("Pearson correlation · BH", ("Matrix",), "线性相关，独立样本，近似二元正态。双侧检验、BH 校正、Fisher z 逐对区间。"),
    "spearman": ("Spearman correlation · BH", ("Matrix",), "单调相关，平均秩。少于 500 行优先用置换 p_perm、q_perm。整行重采样区间。"),
    "cluster": ("Hierarchical clustering", ("Matrix","GroupedMatrix"), "按列 z 标准化，欧氏距离，平均连接，双向最优叶序。变量树报告重采样复现率。"),
    "pca": ("Principal component analysis · PCA", ("Matrix","GroupedMatrix"), "按列 z 标准化，SVD。碎石图显示解释方差区间，分组椭圆估计固定得分轴上的组均值，假定组内近似二元正态。"),
    "deseq2": ("DESeq2 · Wald", ("Counts",), "原始 counts，median ratio 归一化，负二项模型与独立过滤。Wald 95% CI。"),
    "limma": ("limma-voom", ("Counts",), "原始 counts，filterByExpr、TMM、voom 和经验贝叶斯。moderated t 95% CI。"),
    "edger": ("edgeR · QL F-test", ("Counts",), "原始 counts，filterByExpr、TMM 和负二项准似然 F 检验。未提供直接 SE。"),
    "limma_log": ("limma · eBayes", ("LogExpression",), "输入已标准化的 log2 表达量。线性模型与经验贝叶斯，moderated t 95% CI。"),
    "joint": ("Compare contrasts", ("Counts","LogExpression"), "同表、同模型的效应量比较，不合并共享样本。"),
    "expr_qc": ("Differential heatmap · Sample QC", ("Counts","LogExpression"), "差异表达热图、样本相关性、分布和 PCA。"),
    "ora": ("Over-representation · GMT", ("Counts","LogExpression"), "以已检验特征为背景，超几何检验与 BH 校正。"),
    "gsea": ("Preranked GSEA", ("Counts","LogExpression"), "带符号的统计量排序，1000 次基因集置换。"),
    "volcano": ("Volcano plot · BH", ("Volcano",), "原始 p 在整张表重算 BH。q < 0.05 且 |log₂FC| ≥ 1。SE 可用时显示 95% CI。"),
    "forest": ("Forest plot · Meta-analysis", ("Forest",), "2–35 项独立研究，同尺度效应与 SE。逆方差固定效应和 DL 随机效应。"),
    "enrich": ("Over-representation analysis · BH", ("Enrichment",), "单侧超几何检验和 BH。命中比例 Wilson 95% CI。按校正值展示前 15 项。"),
}
MODEL_SCRIPTS = {**dict.fromkeys(("partial","ols","logistic"),"regression"),
                 "km":"survival","cox":"survival","roc":"roc"}
MATRIX_METHODS = ("pearson","spearman","cluster","pca")
EXPRESSION = ("deseq2","limma","edger","limma_log")
EVIDENCE = EXPRESSION + ("volcano","forest","enrich")
DOWNSTREAM = PATHWAYS + ("expr_qc","joint")
TABULAR = tuple(MODEL_SCRIPTS) + MATRIX_METHODS + EVIDENCE + DOWNSTREAM
DESIGNS = ("rm","mixed","two_post","three")
GROUP_EFFECTS = ("games","tukey")
PAIR_EFFECTS = ("pair_py","pair_r")
TEMPLATES = GROUP_EFFECTS + PAIR_EFFECTS + ("intervals",) + DESIGNS + TABULAR
VIEWS = {"points":"Raw points","box":"Box plot + points","violin":"Violin + points","raincloud":"Raincloud"}
THEMES = {"color":"Colorblind friendly","muted":"Muted","mono":"Monochrome"}
MATCHED = ("paired","wilcoxon","friedman","rm","mixed") + PAIR_EFFECTS
RANK = ("kruskal","wilcoxon","friedman")
COMPARE = ("welch","paired")
ADJUST = ("Holm","Bonferroni","Benjamini–Hochberg")


def binding(plan):
    return plan.get("joint") or plan.get("qc") or plan.get("pathway",{})


def upstream_ids(plan):
    link = binding(plan)
    return link["sources"] if "joint" in plan else ([link["upstream"]] if link else [])


def validate_plan(plan):
    if isinstance(plan,dict) and plan.get("method")=="joint":
        from joint_contrasts import validate_joint
        return validate_joint(plan)
    if isinstance(plan,dict) and plan.get("method")=="expr_qc":
        from expression_qc import validate_qc
        return validate_qc(plan)
    fields = {"method","unit","annotation","interval"}
    if isinstance(plan,dict) and plan.get("method") in MODEL_SCRIPTS:
        names = plan.get("variables")
        if (not isinstance(names,list) or not 2<=len(names)<=13 or
                any(not isinstance(k,str) or not k for k in names) or len(set(names))!=len(names)
                or plan.get("interval")!="95% CI"):
            raise ValueError("请指定不同的模型变量，最多 13 列")
        if plan["method"]=="km" and len(names)>3:
            raise ValueError("KM 最多一个分组变量")
        if plan["method"]=="cox" and len(names)<3:
            raise ValueError("Cox 至少选择一个预测变量")
        if plan["method"]=="roc" and len(names)>9:
            raise ValueError("ROC 最多比较 8 个分数")
        fields.add("variables")
        if "options" in plan:
            from model_options import validate
            validate(plan["method"],names,plan["options"])
            fields.add("options")
    if isinstance(plan,dict) and plan.get("method") in PATHWAYS:
        if set(plan)!=fields|{"pathway"} or plan["unit"]!="feature":
            raise ValueError("富集分析来源无效")
        return validate_pathway(plan)
    if isinstance(plan,dict) and "design" in plan:
        from sample_design import validate_spec
        if set(plan)!=fields|{"design"} or plan.get("method") not in EXPRESSION:
            raise ValueError("该方法不支持 SampleInfo")
        validate_spec(plan["design"])
        fields.add("design")
    if (not isinstance(plan,dict) or set(plan) not in (fields,fields|{"view","theme"})
            or plan["method"] not in tuple(METHODS)[1:] or
            plan["annotation"] not in ("none","letters","brackets") or
            plan["interval"] not in ("SD","SEM","95% CI","IQR","Source bounds","Branch support","QL F-test") or
            not isinstance(plan["unit"],str) or not plan["unit"].strip()
            or len(plan["unit"])>100 or not plan["unit"].isprintable()):
        raise ValueError("无效的分析方法或实验单位")
    if "view" in plan and (plan["method"] not in GROUP_EFFECTS or plan["view"] not in tuple(VIEWS)
                            or plan["theme"] not in tuple(THEMES)):
        raise ValueError("不支持的图型或配色")
    if (plan["method"] in RANK)!=(plan["interval"]=="IQR"):
        raise ValueError("秩检验使用中位数和四分位区间")
    if plan["method"] not in COMPARE and plan["annotation"]!="none":
        raise ValueError("当前方法不提供两两显著性标注")
    if (plan["method"]=="intervals") != (plan["interval"]=="Source bounds"):
        raise ValueError("区间图使用来源表上下限")
    if (plan["method"]=="cluster") != (plan["interval"]=="Branch support"):
        raise ValueError("聚类使用变量分支支持率")
    if (plan["method"]=="edger") != (plan["interval"]=="QL F-test"):
        raise ValueError("edgeR 使用 QL F-test")
    if plan["method"]!="edger" and plan["method"] in ("fit","dose","pearson","spearman","pca")+GROUP_EFFECTS+PAIR_EFFECTS+DESIGNS+EVIDENCE and plan["interval"]!="95% CI":
        raise ValueError("该方法使用 95% CI")


def expression_groups(cols):
    pairs = [s.split(":") for s in cols[1:]]
    if any(len(p)!=2 or any(not v or v.strip()!=v for v in p) for p in pairs):
        raise ValueError("样本列名请使用 组名:样本ID")
    groups = [g for g,s in pairs]
    names = list(dict.fromkeys(groups))
    if len(names)!=2 or min(groups.count(g) for g in names)<2:
        raise ValueError("需两组，每组至少两个独立生物学重复")
    if len({s for g,s in pairs})!=len(groups):
        raise ValueError("样本 ID 须全表唯一")
    return names


def prepare_input(table, plan, parent=None, items=None):
    validate_plan(plan)
    method = plan["method"]
    if layout(table) not in METHODS[method][1]:
        raise ValueError("当前表格结构与分析方法不匹配，请更改来源")
    if method=="joint":
        from joint_contrasts import joint_request
        return joint_request(table,plan,parent,items)
    if method=="expr_qc":
        from expression_qc import qc_request
        return qc_request(table,plan,parent)
    if method in PATHWAYS:
        from pathways import pathway_request
        return pathway_request(table,plan,parent)
    if method in MODEL_SCRIPTS:
        names = headers(table)
        if not set(plan["variables"])<=set(names[1:]):
            raise ValueError("模型变量已被更名或删除，请重新选择")
        cols = [names[0],*plan["variables"]]
        indices = [names.index(k) for k in cols]
        rows = [[r[i].strip() for i in indices] for r in table["rows"] if any(v.strip() for v in r)]
        if not 4<=len(rows)<=2000:
            raise ValueError("请提供 4–2000 个独立样本")
        selected = dict(table,headers=cols,rows=rows)
        if "options" in plan:
            from model_options import check_rows
            selected["rows"] = check_rows(selected,method,plan["variables"],plan["options"])
        observations(selected,False)
        return dict(columns=cols,source_columns=cols,rows=rows,plan=plan,source_layout="Matrix",
                    source_name=table.get("name",""))
    paired = method in MATCHED
    if method=="wilcoxon" and len(headers(table))!=2:
        raise ValueError("Wilcoxon 需要两列配对观测")
    if method=="friedman" and len(headers(table))<3:
        raise ValueError("Friedman 需要至少三列配对观测")
    rows = observations(table,paired,allow_missing=method=="mixed")
    if method in TEMPLATES:
        extra = {}
        if method in EXPRESSION:
            cols = headers(table)
            if "design" in plan:
                from sample_design import design_request
                spec = plan["design"]
                extra["design"] = design_request(cols,spec,(items or {}).get(spec["sheet"]))
            else:
                expression_groups(cols)
            if len({row[0] for row in rows})!=len(rows) or any(not row[0] for row in rows):
                raise ValueError("特征 ID 须非空且唯一")
            for i,row in enumerate(rows,1):
                for cell in row[1:]:
                    try:
                        x = float(cell)
                        if not abs(x)<=1e9 or (method!="limma_log" and (x<0 or not x.is_integer())):
                            raise ValueError
                    except ValueError:
                        raise ValueError(f"第 {i} 行需完整数值，Counts 只接受非负整数") from None
        elif method in EVIDENCE:
            cols = headers(table)
        elif method in MATRIX_METHODS:
            cols = headers(table)
            rows = [[v.strip() for v in r] for r in table["rows"] if any(v.strip() for v in r)]
            limit = 150 if method=="cluster" else 2000
            grouped = layout(table)=="GroupedMatrix"
            if grouped and len({r[1] for r in rows})>8:
                raise ValueError("分组矩阵最多支持 8 组")
            if not 4<=len(rows)<=limit or not 2<=len(cols)-(2 if grouped else 1)<=24:
                raise ValueError(f"需 4–{limit} 个独立样本、首列 ID 和 2–24 个变量")
        elif method in ("rm","mixed"):
            order = headers(table)
            if not 2<=len(order)<=8 or len({r[2] for r in rows})<4:
                raise ValueError("需要 2–8 个条件，至少 4 个受试者")
            if len({r[0] for r in rows})!=len(order):
                raise ValueError("存在整列空白")
            rows.sort(key=lambda r:order.index(r[0]))
            cols = ["condition","response","subject"]
        elif method in ("two_post","three"):
            cols = ["A","B","C","response"] if method=="three" else ["A","B","response"]
        elif method in PAIR_EFFECTS:
            if layout(table)=="Column":
                if len(headers(table))!=2:
                    raise ValueError("配对估计图需要恰好两列条件")
                rows = [[a[2],a[1],b[1]] for a,b in zip(rows[::2],rows[1::2])]
            if len(rows)<2:
                raise ValueError("至少需要两对观测")
            cols = ["id","before","after"]
        elif method=="intervals":
            if len(rows)>16 or len({r[4] for r in rows})!=1:
                raise ValueError("每张图区间定义须一致，且最多 16 行，请分表绘制")
            cols = ["label","estimate","low","high","interval"]
        else:
            if layout(table)=="Column":
                order = headers(table)
                if len({r[0] for r in rows})!=len(order):
                    raise ValueError("请移除整列空白")
                rows.sort(key=lambda r:order.index(r[0]))
            if not 2<=len({r[0] for r in rows})<=6:
                raise ValueError("请使用 2–6 个独立组")
            cols = ["group","value"]
        return dict(columns=cols,rows=rows,plan=plan,source_layout=layout(table),**extra,
                    source_columns=headers(table),source_name=table.get("name",""))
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
