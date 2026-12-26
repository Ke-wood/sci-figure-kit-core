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


def annotate(ax, stats, df, opt):
    style = opt.get("annotation","none")
    if style=="none":
        return ""
    if not opt.get("compare") or style not in ("letters","brackets"):
        raise ValueError("显著性标注需要先启用两两比较")
    tab = pd.read_csv("comparisons.csv",dtype={"first":str,"second":str},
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
            ax.text(i,pos+step*.4,marks[key],ha="center",va="bottom",weight="bold",bbox=backdrop)
        ax.set_ylim(bottom,top+step*1.4)
        return "Holm 0.05 · shared letters = not significant"
    sig = [(labels.index(a),labels.index(b),p) for a,b,p in pairs if p<.05]
    if len(sig)>5:
        raise ValueError("超过 5 条显著比较，请改用字母标注")
    for i,(a,b,p) in enumerate(sorted(sig,key=lambda ab:ab[1]-ab[0])):
        h = top+i*step*1.65
        ax.plot([a,a,b,b],[h-step*.24,h,h,h-step*.24],lw=.65,color="#333333")
        ax.text((a+b)/2,h+step*.08,"<0.001" if p<.001 else ("<0.05" if p>=.0495 else f"{p:.3f}"),ha="center",va="bottom",fontsize=7,bbox=backdrop)
    ax.set_ylim(bottom,top+step*1.65*len(sig))
    return "Holm P < 0.05 only" if sig else "No Holm P < 0.05"


def axis_title(opt, axis):
    title = opt.get(axis+"label") or opt[axis]
    unit = opt.get(axis+"unit","").strip()
    return f"{title} ({unit})" if unit else title


def draw(df, stats, opt, audit):
    kind, group, x, y = (opt[k] for k in ("chart","group","x","y"))
    colors = ["#126D83","#C4562A","#6252A2","#168469","#A33762","#947122"]
    if opt.get("palette")=="okabe":
        colors = ["#0072B2","#D55E00","#009E73","#CC79A7","#E69F00","#56B4E9"]
    dark = "#252525" if opt.get("mono") else "#192935"
    english = opt.get("english",False)
    plt.rcParams.update({"font.sans-serif":["SimHei","Microsoft YaHei","DejaVu Sans"],
                         "axes.unicode_minus":False,"pdf.fonttype":42,"svg.fonttype":"none",
                         "font.size":8,"axes.spines.right":False,"axes.spines.top":False,
                         "axes.linewidth":.7,"text.parse_math":False})
    width = 89 if opt.get("single") else 183
    fig, ax = plt.subplots(figsize=(width/25.4, 60/25.4), dpi=300, layout="constrained")
    ax.set_axisbelow(True)
    if opt.get("grid",True):
        ax.grid(axis="y", color="#e5e5e5" if opt.get("mono") else "#E3E8EC", linewidth=.5)
    desc = "均值逐点 95% CI (OLS)" if kind in ("fit","dose") else "均值 ± "+opt["error"]
    if kind!="fit" and opt["error"]=="95% CI":
        desc = "均值及 95% t CI"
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
    if group and stats.series.nunique() > len(colors):
        raise ValueError("系列超过 6 组，请分面或筛选后再绘图")
    for i,(label, s) in enumerate(stats.groupby("series", sort=False)):
        c = "#303030" if opt.get("mono") else colors[i]
        raw = df[df[group]==label] if group else df
        marker = ["o","s","^","D","v","P"][i]
        if kind in ("dot","bar"):
            pos = np.arange(len(s))
            if kind=="bar":
                ax.bar(pos, s["mean"], width=.62, color="none", edgecolor=c, linewidth=.9)
            if not opt.get("spread"):
                for j,key in enumerate(s.x):
                    vals = raw.loc[raw[x]==key,y]
                    ax.scatter(j+np.linspace(-.18,.18,len(vals)+2)[1:-1], vals,
                               color=c, alpha=.42, s=10, linewidths=0)
            ax.errorbar(pos, s["mean"], yerr=(s.upper-s.lower)/2, fmt="o", ms=4,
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
    note = annotate(ax,stats,df,opt)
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
    for ext in ("png","pdf","svg"):
        fig.savefig("out."+ext)
    plt.close(fig)


if __name__ == "__main__":
    raw = Path("data.csv").read_bytes()
    opts = json.loads(Path("settings.json").read_text("utf8"))
    from studio_analysis import analyse
    frame, stats, audit = analyse(raw, opts)
    draw(frame, stats, opts, audit)
    Path("input.sha256").write_text(hashlib.sha256(raw).hexdigest(), encoding="ascii")
