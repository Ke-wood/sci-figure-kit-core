# figwork: data=data.csv
# figwork: size=nature2
# figwork: dpi=300
# figwork: out=out.png
# figwork: vector=pdf,svg
"""Standalone renderer copied into each Studio project."""
from pathlib import Path
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def compact_letters(labels, pairs):
    """Split and absorb sets, then verify all pairwise decisions."""
    if len(labels)>12:
        raise ValueError("字母标注最多 12 组，更多组请查 comparisons.csv")
    cols = [set(labels)]
    for a,b,p in pairs:
        if p>=.05:
            continue
        split = []
        for col in cols:
            split.extend([col-{a},col-{b}] if {a,b}<=col else [col])
        cols = []
        for col in sorted(split,key=len,reverse=True):
            if not any(col<=other for other in cols):
                cols.append(col)
    cols.sort(key=lambda col:min(labels.index(v) for v in col))
    if len(cols)>26:
        raise ValueError("标注过密，请使用比较表")
    out = {v:"".join(chr(97+i) for i,c in enumerate(cols) if v in c) for v in labels}
    if any(bool(set(out[a]) & set(out[b])) != (p>=.05) for a,b,p in pairs):
        raise ValueError("字母标记无法复现原始比较矩阵")
    return out


def annotate(ax, stats, df, opt, comparisons=None):
    style = opt.get("annotation","none")
    if style=="none":
        return ""
    if not opt.get("compare") or style not in ("letters","brackets"):
        raise ValueError("显著性标注需要先启用两两比较")
    if isinstance(comparisons,pd.DataFrame):
        tab = comparisons
    else:
        tab = pd.read_csv("comparisons.csv" if comparisons is None else comparisons,
                          dtype={"first":str,"second":str},
                          keep_default_na=False,float_precision="round_trip")
    pairs = list(tab[["first","second","p_holm"]].itertuples(index=False,name=None))
    labels = list(stats.x)
    if len(pairs)!=len(labels)*(len(labels)-1)//2:
        raise ValueError("比较表不完整")
    bottom,top = ax.get_ylim()
    step = (top-bottom)*.085
    backdrop = dict(facecolor="white",edgecolor="none",pad=.35)
    if style=="letters":
        marks = compact_letters(labels,pairs)
        for i,key in enumerate(labels):
            pos = max(stats.upper.iloc[i],df.loc[df[opt["x"]]==key,opt["y"]].max())
            ax.text(i,pos+step*.4,marks[key],ha="center",va="bottom",weight="bold",bbox=backdrop,gid=f"sig-letter-{i}")
        ax.set_ylim(bottom,top+step*1.4)
        return "Holm 0.05 · shared letters = not significant"
    sig = [(labels.index(a),labels.index(b),p) for a,b,p in pairs if p<.05]
    if len(sig)>5:
        raise ValueError("超过 5 条显著比较，请改用字母标注")
    for i,(a,b,p) in enumerate(sorted(sig,key=lambda ab:ab[1]-ab[0])):
        h = top+step*.32+i*step*1.65
        if opt.get("design")=="independent":
            ax.figure.__dict__.setdefault("sf_pairs",{})[f"sig-label-{i}"] = (labels[a],labels[b])
        ax.plot([a,a,b,b],[h-step*.24,h,h,h-step*.24],lw=.65,color="#333333",gid=f"sig-bracket-{i}")
        ax.text((a+b)/2,h+step*.08,"<0.001" if p<.001 else ("<0.05" if p>=.0495 else f"{p:.3f}"),ha="center",va="bottom",fontsize=7,bbox=backdrop,gid=f"sig-label-{i}")
    ax.set_ylim(bottom,top+step*(.32+1.65*len(sig)))
    return "Holm P < 0.05 only" if sig else "No Holm P < 0.05"


def axis_title(opt, axis):
    title = opt.get(axis+"label") or opt[axis]
    if opt.get("english_axes") and not opt.get(axis+"label"):
        names = {"时间":"Time","浓度":"Concentration","组别":"Group","处理":"Treatment","剂量":"Dose",
                 "温度":"Temperature","响应":"Response","测量值":"Measurement","读数":"Reading",
                 "样本":"Sample","去除率":"Removal","因子":"Factor"}
        title = names.get(title,title)
    unit = opt.get(axis+"unit","").strip()
    return f"{title} ({unit})" if unit else title


def cells(fig, ax, stats, opt, desc, colors):
    series = list(stats.series.unique())
    columns = list(stats.x.unique())
    if len(series)<2 or len(columns)<2:
        raise ValueError("双因素图至少需要两行两列不同的类别")
    if opt.get("annotation","none")!="none" or opt.get("identity"):
        raise ValueError("双因素图不能应用两两比较标注或 1:1 线")
    if opt["chart"]=="heat":
        if len(series)>7 or len(columns)>(5 if opt.get("single") else 10):
            raise ValueError("格子过多，误差标注将重叠。请用双栏或筛选数据")
        matrix = stats.pivot(index="series",columns="x",values="mean").reindex(index=series,columns=columns)
        cmap = "Greys" if opt.get("mono") else "cividis" if opt.get("palette")=="okabe" else "viridis"
        image = ax.imshow(matrix.to_numpy(),cmap=cmap,aspect="auto",interpolation="none")
        ax.set_xticks(range(len(columns)),columns)
        ax.set_yticks(range(len(series)),series)
        ax.set(xlabel=axis_title(opt,"x"),ylabel=opt["group"])
        ax.grid(False)
        if opt.get("heat_lines"):
            ax.set_xticks(np.arange(len(columns)-1)+.5,minor=True)
            ax.set_yticks(np.arange(len(series)-1)+.5,minor=True)
            ax.grid(which="minor",color="white",linewidth=.7)
            ax.tick_params(which="minor",length=0)
        for r in stats.itertuples():
            rgb = np.array(image.cmap(image.norm(r.mean))[:3])
            lum = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4) @ [.2126,.7152,.0722]
            err = f" ± {(r.upper-r.lower)/2:.2g}" if pd.notna(r.upper) else ""
            n = str(int(r.n)) if pd.notna(r.n) else "?"
            ax.text(columns.index(r.x),series.index(r.series),f"{r.mean:.3g}{err}\nn={n}",
                    ha="center",va="center",fontsize=6.5,color="black" if lum>.18 else "white")
        fig.colorbar(image,ax=ax,pad=.02,label=axis_title(opt,"y"))
        if matrix.isna().any().any():
            desc += "   blank = missing" if opt.get("english") else "   空白为缺测"
        ax.set_title(desc,loc="left",fontsize=8)
    else:
        if len(series)>(2 if opt.get("single") else 4) or len(columns)>6:
            raise ValueError("分面布局最多四个系列，单栏两个，每个系列最多六个条件")
        ax.remove()
        axes = fig.subplots(1,len(series),sharey=True)
        for i,(panel,label) in enumerate(zip(axes,series)):
            sub = stats[stats.series==label].set_index("x").reindex(columns)
            panel.errorbar(range(len(columns)),sub["mean"],yerr=(sub.upper-sub.lower)/2,
                           fmt="o",capsize=3.2,lw=.85,ms=2.4,barsabove=True,color=colors[i])
            labels = [str(c)+(f"\nn={int(n)}" if pd.notna(n) else "") for c,n in zip(columns,sub.n)]
            panel.set_xticks(range(len(columns)),labels,fontsize=7,rotation=25 if len(columns)>4 else 0)
            panel.set_xlim(-.5,len(columns)-.5)
            panel.set_title(f"({chr(97+i)})  {label}",fontsize=8)
            if opt.get("grid",True):
                panel.grid(axis="y",color="#e4e4e4",lw=.5)
        axes[0].set_ylabel(axis_title(opt,"y"))
        fig.supxlabel(axis_title(opt,"x"),fontsize=8)
        fig.suptitle(desc,fontsize=8)


def export(fig):
    for ext in ("png","pdf","svg"):
        fig.savefig("out."+ext)
    plt.close(fig)


def _render_figure(df, stats, opt, audit, comparisons=None, record=False, draw_groups=None):
    kind, group, x, y = (opt[k] for k in ("chart","group","x","y"))
    colors = ["#126D83","#C4562A","#6252A2","#168469","#A33762","#947122"]
    if opt.get("palette")=="okabe":
        colors = ["#0072B2","#D55E00","#009E73","#CC79A7","#E69F00","#56B4E9"]
    if opt.get("mono_single") and stats.series.nunique()==1:
        opt = dict(opt,mono=True)
    if opt.get("mono"):
        colors = ["#303030"]*len(colors)
    dark = "#252525" if opt.get("mono") else "#192935"
    english = opt.get("english",False)
    plt.rcParams.update({"font.sans-serif":["SimHei","Microsoft YaHei","DejaVu Sans"],
                         "axes.unicode_minus":False,"pdf.fonttype":42,"svg.fonttype":"none",
                         "font.size":8,"axes.spines.right":False,"axes.spines.top":False,
                         "axes.linewidth":.7,"text.parse_math":False})
    width = 89 if opt.get("single") else 183
    if record:
        audit["presentation"] = dict(
            chart=kind, template="studio_chart.py", version=3,
            template_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            size_mm=[width,60],dpi=300,units=[opt.get("xunit",""),opt.get("yunit","")],
            axes=[axis_title(opt,"x"),axis_title(opt,"y")],
            scale=["log" if kind=="dose" else "category" if kind in ("heat","panels","bar","dot") else "linear",
                   "category" if kind=="heat" else "linear"],
            colors=colors[:stats.series.nunique()] if kind!="heat" else
                   ("Greys" if opt.get("mono") else "cividis" if opt.get("palette")=="okabe" else "viridis"),
            annotation=opt.get("annotation","none"), identity=bool(opt.get("identity")),
            grid=bool(opt.get("heat_lines") if kind=="heat" else opt.get("grid",True)),
            domain=opt.get("domain","general"),selection=opt.get("selection","manual"),
            mono=bool(opt.get("mono")))
        Path("analysis.json").write_text(json.dumps(audit,indent=2,allow_nan=False),encoding="utf8")
    fig, ax = plt.subplots(figsize=(width/25.4, 60/25.4), dpi=300, layout="constrained")
    ax.set_axisbelow(True)
    if opt.get("grid",True):
        ax.grid(axis="y", color="#e5e5e5" if opt.get("mono") else "#E3E8EC", linewidth=.5)
    desc = "均值逐点 95% CI (OLS)" if kind in ("fit","dose") else "均值 ± "+opt["error"]
    if kind!="fit" and opt["error"]=="95% CI":
        desc = "均值及 95% t CI"
    if opt["error"]=="Bootstrap":
        desc = "Mean and 95% bootstrap CI (2,000)"
    if kind=="dose":
        ax.set_xscale("log")
        # Math parsing stays off for arbitrary user labels, including currency.
        from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
        low,high = stats.x.min(),stats.x.max()
        decades = np.arange(np.ceil(np.log10(low)-1e-10),np.floor(np.log10(high)+1e-10)+1)
        limit = 5 if width==89 else 8
        ticks = (10.**decades[::int(np.ceil(len(decades)/limit))] if len(decades)>=3
                 else np.geomspace(low,high,4))
        ax.xaxis.set_major_locator(FixedLocator(ticks))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value,_: f"{value:.5g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        desc = "LL.4  均值逐点 95% CI"
    if stats.n.isna().any():
        desc += "   n 未提供"
    elif (stats.n==1).any():
        desc += "   n=1 无法估计误差"
    if kind in ("fit","dose") and np.allclose(stats.upper,stats.lower,rtol=1e-13,atol=0):
        desc += "   残差近零"
    if english:
        for key,value in [("均值逐点","Pointwise mean"),("均值及","Mean and"),("均值","Mean"),
                          ("未提供","unreported"),("无法估计误差","error unavailable"),
                          ("残差近零","near-zero residuals")]:
            desc = desc.replace(key,value)
    if opt.get("design") in ("paired","repeated"):
        desc += "   paired" if english else "   同一 ID 连线"
    if kind in ("heat","panels"):
        cells(fig,ax,stats,opt,desc,colors)
        return fig
    if group and stats.series.nunique() > len(colors):
        raise ValueError("系列超过 6 组，请分面或筛选后再绘图")
    for i,(label, s) in enumerate(stats.groupby("series", sort=False)):
        c = "#303030" if opt.get("mono") else colors[i]
        raw = df[df[group]==label] if group else df
        marker = ["o","s","^","D","v","P"][i]
        if kind in ("dot","bar"):
            pos = np.arange(len(s))
            if draw_groups:
                desc = draw_groups(ax,s,raw,x,y,kind,desc)
            else:
                if kind=="bar":
                    ax.bar(pos, s["mean"], width=.62, color="none", edgecolor=c, linewidth=.9)
                if opt.get("design") in ("paired","repeated"):
                    linked = raw.pivot(index=opt["subject"],columns=x,values=y).reindex(columns=s.x)
                    ax.plot(pos,linked.to_numpy().T,marker=".",ms=3,lw=.6,alpha=.45,color=c)
                elif not opt.get("spread"):
                    for j,key in enumerate(s.x):
                        vals = raw.loc[raw[x]==key,y]
                        ax.scatter(j+np.linspace(-.18,.18,len(vals)+2)[1:-1], vals,
                                   color=c, alpha=.42, s=10, linewidths=0)
                ax.errorbar(pos, s["mean"], yerr=[s["mean"]-s.lower,s.upper-s["mean"]], fmt="o", ms=4,
                            capsize=3, color=dark, linewidth=1, zorder=4)
            labels = [str(a) + (f"\n(n={int(n)})" if pd.notna(n) else "") for a,n in zip(s.x,s.n)]
            ax.set_xticks(pos, labels, rotation=30 if len(pos)>width/20 else 0)
            ax.set_xlim(-.5, len(pos)-.5)
        else:
            counts = sorted({int(a) for a in s.n.dropna()})
            name = str(label) + ("  n="+",".join(map(str,counts)) if counts else "")
            if kind in ("fit","dose"):
                ax.scatter(raw[x], raw[y], color=c, marker=marker, s=10, alpha=.7, linewidths=0)
                ax.fill_between(s.x,s.lower,s.upper,color=c,alpha=.16,linewidth=0)
                ax.plot(s.x,s["mean"],color=c,lw=1,label=name,ls=["-","--",":","-.","--",":"][i])
            else:
                ax.errorbar(s.x,s["mean"],yerr=(s.upper-s.lower)/2,fmt=marker+"-",color=c,
                            ms=3,lw=1,capsize=2,label=name)
    if kind in ("fit","line","dose"):
        ax.legend(frameon=False,fontsize=7,loc="upper left",bbox_to_anchor=(1,1))
    if opt.get("identity"):
        if (kind!="fit" or opt.get("comparable") is not True or not opt.get("xunit","").strip()
                or opt["xunit"].strip()!=opt.get("yunit","").strip()):
            raise ValueError("1:1 线要求线性回归、确认轴可比并填写相同单位")
        low, high = min(ax.get_xlim()[0],ax.get_ylim()[0]),max(ax.get_xlim()[1],ax.get_ylim()[1])
        ax.plot([low,high],[low,high],ls="--",lw=.8,color="#666666",zorder=0)
        ax.set(xlim=(low,high),ylim=(low,high),aspect="equal")
        desc += "   1:1"
    note = annotate(ax,stats,df,opt) if comparisons is None else annotate(ax,stats,df,opt,comparisons)
    if kind=="dose":
        ed = audit["diagnostics"][0]["effective_doses"][1]
        note = f"ED50 {ed['Estimate']:.3g} (95% CI {ed['Lower']:.3g} to {ed['Upper']:.3g}) " + opt.get("xunit","")
    if kind=="fit" and not group:
        d = audit["diagnostics"][0]
        cv = d["loocv_rmse"]
        note = f"RMSE  fit {d['training_rmse']:.3g}   LOOCV " + ("NA" if cv is None else f"{cv:.3g}")
    if not english:
        note = note.replace("Holm 0.05 · shared letters = not significant","Holm 校正后共享字母表示未检出差异")
        note = note.replace("Holm P < 0.05 only","仅显示 Holm 校正 P < 0.05 的比较")
        note = note.replace("No Holm P < 0.05","Holm 校正后未检出差异")
    if note:
        fig.suptitle(note,fontsize=7,color=dark,x=.5)
    ax.set(xlabel=axis_title(opt,"x"),ylabel=axis_title(opt,"y"))
    ax.set_title(desc,fontsize=8,color=dark,loc="left")
    return fig


def draw(df, stats, opt, audit):
    fig = _render_figure(df, stats, opt, audit, record=True)
    export(fig)


def from_snapshot(request, audit, folder, view=None, *,display=None,summarize=None,draw_groups=None):
    if view not in (None,"dot","bar"):
        raise ValueError("view 仅支持 dot 或 bar")
    if not isinstance(request,dict) or not isinstance(audit,dict):
        raise ValueError("快照参数无效")
    plan = request.get("plan")
    if not isinstance(plan,dict):
        raise ValueError("缺少分析参数")
    method = plan.get("method")
    if method not in ("welch","paired","oneway","welch_anova","fit","dose","factorial"):
        raise ValueError("仅支持旧版非秩检验图")
    columns, rows = request.get("columns"), request.get("rows")
    if (not isinstance(columns,list) or not columns
            or any(not isinstance(name,str) or not name for name in columns)
            or len(set(columns))!=len(columns)
            or not isinstance(rows,list) or not rows
            or any(not isinstance(row,(list,tuple)) or len(row)!=len(columns) for row in rows)):
        raise ValueError("原始观测格式无效")

    paired, factor, xy = method=="paired", method=="factorial", method in ("fit","dose")
    chart = method if xy else "heat" if factor else view or "dot"
    x = columns[0]
    y = "Y" if xy else "Response"
    group = "Factor B" if factor else ""
    subject = "Subject" if paired else ""
    needed = [x,y] + ([group] if group else []) + ([subject] if subject else [])
    if len(set(needed))!=len(needed) or not set(needed)<=set(columns):
        raise ValueError("快照列名与分析请求不匹配")

    records = [["" if value is None else str(value) for value in row] for row in rows]
    frame = pd.DataFrame(records, columns=columns, dtype=str)
    for column in [y] + ([x] if xy else []):
        values = pd.to_numeric(frame[column], errors="coerce")
        if not np.isfinite(values.to_numpy(dtype=float)).all():
            raise ValueError(f"原始观测列 {column} 含非有限数字")
        frame[column] = values.astype(float)

    if paired:
        design = "paired" if len(set(frame[x]))==2 else "repeated"
    else:
        design = "factorial" if factor else "independent"
    opt = dict(
        x=x,y=y,chart=chart,group=group,subject=subject,
        compare=method in ("welch","paired"),annotation=plan.get("annotation","none"),
        independent=not paired,design=design,experimental_unit=plan.get("unit",""),
        error=plan.get("interval","95% CI"),english=True,palette="okabe",
    )
    if xy or request.get("source_layout")=="Long":
        source_columns = request.get("source_columns")
        if not isinstance(source_columns,list) or len(source_columns)<2:
            raise ValueError("缺少原始列名")
        opt.update(xlabel=str(source_columns[0]), ylabel=str(source_columns[1]))

    folder = Path(folder)
    types = {"series":str}
    if not xy:
        types["x"] = str
    stats = pd.read_csv(folder/"estimates.csv", dtype=types, keep_default_na=False,
                        na_values={"n":[""],"lower":[""],"upper":[""]},
                        float_precision="round_trip")
    if not {"series","x","n","mean","lower","upper"} <= set(stats.columns):
        raise ValueError("estimates.csv 字段不完整")
    if xy:
        stats["x"] = pd.to_numeric(stats["x"], errors="raise")
    for column in ("n","mean","lower","upper"):
        stats[column] = pd.to_numeric(stats[column], errors="coerce")
    if display and method in ("welch","oneway","welch_anova"):
        groups = [[name,frame.loc[frame[x]==name,y].tolist(),0,0] for name in stats.x]
        for j,(_,_,mean,err) in enumerate(summarize(groups,display)):
            low,high = err if isinstance(err,(tuple,list)) else (mean-err,mean+err)
            stats.loc[j,["mean","lower","upper"]] = mean,low,high
        opt["error"] = display
    return _render_figure(frame, stats, opt, audit, comparisons=folder/"comparisons.csv",draw_groups=draw_groups)


if __name__ == "__main__":
    raw = Path("data.csv").read_bytes()
    opts = json.loads(Path("settings.json").read_text("utf8"))
    from studio_analysis import analyse
    frame, stats, audit = analyse(raw, opts)
    draw(frame, stats, opts, audit)
    Path("input.sha256").write_text(hashlib.sha256(raw).hexdigest(), encoding="ascii")
