"""Publication heuristics. No analysis, data modification or pass certificate."""
import json
from methods import MODEL_SCRIPTS
from pathlib import Path
from proof_colors import color_risks
from graph_style import COLORS

PCA_HINT = "得分与载荷不标单点误差，请配套展示碎石图的解释方差区间"


def layout_proof(notes,panels,items):
    graphs = [items[p["graph"]] for p in panels]
    linked = {g["source"] for g in graphs if g.get("appearance",{}).get("view")=="scree"
              and items[g["source"]].get("plan",{}).get("method")=="pca"}
    paired = {chr(65+i)+" · "+PCA_HINT for i,g in enumerate(graphs) if g["source"] in linked}
    return [note for note in notes if note not in paired]


def print_checks(dpi,font=None,stroke=None):
    out = []
    if dpi<300:
        out.append(f"位图 {dpi:g} dpi，建议至少 300 dpi")
    if font is not None and font<7:
        out.append(f"最小字号 {font:.2g} pt，建议至少 7 pt")
    if stroke is not None and stroke<.5:
        out.append(f"线宽 {stroke:.2g} pt，建议至少 0.5 pt")
    return out


def inspect_render(fig,folder,style,audit):
    from matplotlib.container import ErrorbarContainer
    from matplotlib.collections import PolyCollection
    from matplotlib.text import Text
    import numpy as np
    fine = style.get("fine",{})
    spec = fine.get("publication",{})
    texts = [t for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
    sizes = [t.get_fontsize() for t in texts]
    widths = [s.get_linewidth() for ax in fig.axes for s in ax.spines.values() if s.get_visible()]
    bars,empty,interval = 0,0,False
    collision = False
    renderer = fig.canvas.get_renderer()
    captions = [t.get_window_extent(renderer) for t in fig.texts if t in texts]
    for i,box in enumerate(captions):
        collision |= any(box.overlaps(b) for b in captions[:i])
    for ax in fig.axes:
        labels = [*ax.texts,ax.xaxis.label,ax.yaxis.label,ax.title]
        for axis in (ax.xaxis,ax.yaxis):
            lo,hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                if lo<=tick.get_loc()<=hi:
                    labels.extend((tick.label1,tick.label2))
        for t in labels:
            if t.get_visible() and t.get_text() and any(t.get_window_extent(renderer).overlaps(b) for b in captions):
                collision = True
        for obj in ax.containers:
            if isinstance(obj,ErrorbarContainer):
                for col in obj.lines[2]:
                    if not col.get_visible() or col.get_alpha()==0:
                        continue
                    widths.extend(col.get_linewidths())
                    for seg in col.get_segments():
                        if len(seg)==2 and np.isfinite(seg).all() and np.any(seg[0]!=seg[1]):
                            bars += 1
                        else:
                            empty += 1
        for line in ax.lines:
            if line.get_visible() and (line.get_gid() or "").startswith("ci-horizontal-"):
                interval |= bool(np.ptp(line.get_xdata())>0)
        cells = [t.get_text() for t in ax.texts if t.get_visible() and "\nn=" in t.get_text()]
        if ax.images and cells:
            interval |= any("±" in t for t in cells)
            empty += sum("±" not in t for t in cells)
        for col in ax.collections:
            if isinstance(col,PolyCollection) and col.get_visible() and col.get_alpha()!=0:
                if audit.get("presentation",{}).get("chart") in ("fit","dose") or col.get_gid()=="confidence-band":
                    for path in col.get_paths():
                        x,y = path.vertices.T
                        if len(x)>3 and abs(x@np.roll(y,1)-y@np.roll(x,1))>0:
                            interval = True
    hints = print_checks(300,min(sizes,default=None),min(widths,default=spec.get("stroke_pt")))
    if fine.get("native",{}).get("sig",{}).get("hidden"):
        hints.append("显著性标注已隐藏，请核对统计说明")
    if any(t["role"]=="points" and not t.get("hidden") for t in fine.get("native",{}).get("extra",[])):
        hints.append("散点副本使用相同观测，请勿重复计算样本量")
    if any(t.get("hidden") for t in fine.get("native",{}).get("comparisons",{}).values()):
        hints.append("部分比较标注设置为隐藏，请在图注中说明筛选规则")
    if collision:
        hints.append("图内说明与刻度或其他文字可能重叠，请调整版面")
    result = audit.get("template_result",{})
    method = audit["desktop_plan"]["method"]
    if method=="joint":
        if style["view"]=="effects" and result["summary"]["missing_CI"]:
            hints.append("原模型没有提供全部效应区间，请在图注注明")
        if style["view"]=="joint_heat" and not result["heat"]:
            hints.append("当前筛选没有入选特征")
    elif method=="expr_qc":
        if style["view"]=="de_heat" and not result["genes"]:
            hints.append("当前筛选无可显示的差异特征")
        if style["view"]=="sample_pca" and result["summary"]["PC2"]<1e-12:
            hints.append("表达矩阵缺少第二个有效主成分")
    elif method=="gsea":
        if result["summary"]["ties"]>0:
            hints.append("排序存在并列，按特征 ID 定序。请核对排序敏感性")
    elif method=="edger":
        hints.append("edgeR QL F-test 未直接提供 log2FC 标准误，请在图注说明")
    elif method=="volcano" and result["summary"]["missing_SE"]:
        hints.append(f'{result["summary"]["missing_SE"]} 项缺少标准误，未绘制相应区间')
    elif method in ("pearson","spearman"):
        if any(pair.get("lower95") is None for pair in result["pairs"]):
            hints.append("部分变量对无有效区间，请检查并列秩和样本量")
        if len(result["variables"])>7 or style["view"]=="coefficients":
            hints.append("相关区间在 Pairs 表中，投稿时请附表或注明")
    elif method=="cluster":
        if result["valid_boot"]<.9*result["bootstrap"]:
            hints.append("变量分支有效重采样不足，支持率不可用")
        elif len(result["variables"])>12:
            hints.append("分支支持率见 Branches 表，请在图注注明")
    elif method=="pca":
        if style["view"]=="scores" and any(g["status"]!="OK" for g in result.get("ellipses",[])):
            hints.append("部分组无法估计均值置信椭圆，请查阅 Mean regions 表")
        if result["lower95"][0] is None:
            hints.append("解释方差有效重采样不足，区间不可用")
        elif style["view"]!="scree":
            hints.append(PCA_HINT)
    elif method=="cox" and "PH test" in result["tables"] and result["tables"]["PH test"][1][-1] is None:
        hints.append("全局比例风险检验不可估计，请检查事件时间")
    elif method=="logistic" and style["view"] in ("model_roc","calibration"):
        tables = result["tables"]
        if dict(tables["Summary"][1:])["Validation"]=="In-sample":
            hints.append("使用训练样本评价，请注明并考虑折外预测")
        if style["view"]=="model_roc" and tables["Validation"][1][2]==tables["Validation"][1][3]:
            hints.append("AUC 重采样区间退化，请谨慎解释")
    elif method=="roc":
        if any(row[2] is None for row in result["tables"]["AUC"][1:]):
            hints.append("部分 AUC 区间无法估计，请核对各类样本数及退化分数")
    elif method in ("ols","logistic") and style["view"] in ("residuals","influence","qq"):
        pass  # Diagnostic plots show individual observations, not estimates.
    elif any("no_error" in stack for stack in fine.get("layers",{}).values()):
        hints.append("已主动隐藏部分或全部误差线，请核对图注与区间说明")
    elif not (bars or interval):
        hints.append("未识别到有效误差线或区间，请核对重复数、误差定义与图注")
    elif empty:
        hints.append(f"{empty} 处误差为空或为零，请核对原始重复与估计范围")
    if any(any(v in t.get_text().lower() for v in ("未提供","无法估计误差","unreported","error unavailable")) for t in texts):
        hints.append("图中有未提供或无法估计的误差，请注明原因")
    groups = audit.get("template_result",{}).get("groups",[])
    names = [g["group"] for g in groups if isinstance(g,dict) and "group" in g] if isinstance(groups,list) else []
    if (folder/"description.json").exists():
        names = [g[0] for g in json.loads((folder/"description.json").read_text("utf8"))["groups"]]
    palette = COLORS[style["theme"]]
    colors = {name:fine.get("colors",{}).get(name,palette[i%len(palette)]) for i,name in enumerate(names)}
    if hasattr(fig,"design_colors"):
        colors = fig.design_colors
    if hasattr(fig,"group_palette"):
        colors = fig.group_palette
    if not colors:
        colors = fine.get("colors",{})
    if colors:
        try:
            hints.extend(color_risks(colors))
        except ValueError:
            hints.append("分组配色需人工复核")
    elif method not in ("pearson","spearman","cluster","pca","deseq2","limma","limma_log","edger",*MODEL_SCRIPTS,"joint","expr_qc","ora","gsea","volcano","forest","enrich"):
        hints.append("未取得分组配色，请人工检查色觉与灰阶可辨性")
    (folder/"proof.json").write_text(json.dumps(hints),"utf8")


def layout_checks(item):
    from note_paint import bounds
    from layout_notes import geometry,crop_rect
    from PySide6.QtCore import QRectF
    notes = print_checks(item["dpi"])
    page = QRectF(0,0,item["width"],item["height"])
    headers = [QRectF(p["x"],p["y"],6,6) for p in item["panels"]] if item["labels"] else []
    occupied = []
    for i,n in enumerate(item.get("annotations",[]),1):
        r = bounds(item,n)
        label = f"标注 {i} · "
        if item.get("uniform",{}).get("legend") and r.intersects(QRectF(0,item["height"]-12,item["width"],12)):
            notes.append(label+"可能遮挡共享图例")
        notes.extend(label+hint for hint in print_checks(300,n["font"] if "text" in n else None,
                                                          n["stroke"] if n["kind"]!="text" else None))
        if n["kind"]=="scale":
            notes.append(label+"请按当前源图与版面尺寸复核比例尺校准")
        if n["kind"]=="inset":
            _,(_,_,sw,sh) = crop_rect(item,n)
            _,_,w,h = geometry(item,n)
            dpi = item["dpi"]/min(w/sw,h/sh)
            if dpi<299.5:
                notes.append(label+f"局部放大有效分辨率约 {dpi:.0f} dpi，请提高整页 dpi")
            notes.append(label+"放大区域按分图相对位置取样，请复核内容")
        if n["kind"] in ("text","scale","inset"):
            if not page.contains(r):
                notes.append(label+"可能超出页面")
            if any(r.intersects(box) for box in headers):
                notes.append(label+"可能遮挡分图编号")
            for j,box in occupied:
                if r.intersects(box):
                    notes.append(label+f"与标注 {j} 可能重叠")
                    break
            occupied.append((i,r))
    return notes


def graph_checks(doc):
    obj = doc.book.items[doc.current]
    source = doc.book.items[obj["source"]]
    page = doc.pages[doc.current]
    spec = obj.get("appearance",{}).get("fine",{}).get("publication",{})
    hints = print_checks(spec.get("dpi",300))
    if page.graph_message:
        hints.append(page.graph_message)
    if page.rendered:
        path = Path(page.rendered.name)/"proof.json"
        if path.is_file():
            return hints+json.loads(path.read_text("utf8"))
    report = doc.pages[obj["source"]]
    if "plan" in source and report.snapshot and report.tmp:
        audit = json.loads((Path(report.tmp.name)/"analysis.json").read_text("utf8"))
        pres = audit.get("presentation",{})
        hints.extend(print_checks(pres.get("dpi",300)))
        if not audit.get("interval") or audit.get("caution"):
            hints.append(audit.get("caution") or "未找到误差定义，请复核")
        palette = pres.get("colors")
        if isinstance(palette,list):
            try:
                hints.extend(color_risks({f"系列 {i+1}":c for i,c in enumerate(palette)}))
            except ValueError:
                hints.append("需人工核对系列配色")
    elif "plan" in source:
        hints.append("分析结果尚未就绪，请先完成分析")
    hints.append("当前仅检查已有参数。应用出版设置或加入 Layout 后可检查实际绘制的文字、线宽和误差。")
    return hints


def show_report(parent,hints):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QDialogButtonBox
    dialog = QDialog(parent)
    dialog.setWindowTitle("投稿前检查")
    dialog.resize(590,440)
    layout = QVBoxLayout(dialog)
    text = QPlainTextEdit(readOnly=True)
    rows = list(dict.fromkeys(hints))
    text.setPlainText("自动提示 · "+str(len(rows))+" 项\n\n"+
                      "\n\n".join(f"{i}. {v}" for i,v in enumerate(rows,1))+
                      "\n\n经验阈值，不能替代期刊要求。请复核标注与数据的遮挡、误差类型、独立重复、校准及实际印刷配色。")
    layout.addWidget(text)
    close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    close.rejected.connect(dialog.reject)
    layout.addWidget(close)
    dialog.exec()
