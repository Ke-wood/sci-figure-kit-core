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


def draw(df, stats, opt):
    kind, group, x, y = (opt[k] for k in ("chart","group","x","y"))
    colors = ["#126D83","#C4562A","#6252A2","#168469","#A33762","#947122"]
    plt.rcParams.update({"font.sans-serif":["SimHei","Microsoft YaHei","DejaVu Sans"],
                         "axes.unicode_minus":False,"pdf.fonttype":42,"svg.fonttype":"none",
                         "font.size":8,"axes.spines.right":False,"axes.spines.top":False,
                         "axes.linewidth":.7,"text.parse_math":False})
    width = 89 if opt.get("single") else 183
    fig, ax = plt.subplots(figsize=(width/25.4, 60/25.4), dpi=300, layout="constrained")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E3E8EC", linewidth=.5)
    desc = "均值逐点 95% CI (OLS)" if kind in ("fit","dose") else "均值 ± "+opt["error"]
    if kind!="fit" and opt["error"]=="95% CI":
        desc = "均值及 95% t CI"
    if kind=="dose":
        ax.set_xscale("log")
        desc = "LL.4  均值逐点 95% CI"
    if stats.n.isna().any():
        desc += "   n 未提供"
    elif (stats.n==1).any():
        desc += "   n=1 无法估计误差"
    if kind in ("fit","dose") and np.allclose(stats.upper,stats.lower,rtol=1e-13,atol=0):
        desc += "   残差近零"
    if group and stats.series.nunique() > len(colors):
        raise ValueError("系列超过 6 组，请分面或筛选后再绘图")
    for i,(label, s) in enumerate(stats.groupby("series", sort=False)):
        c = "#303740" if opt.get("mono") else colors[i]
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
                        capsize=3, color="#192935", linewidth=1, zorder=4)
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
    ax.set(xlabel=opt.get("xlabel") or x,ylabel=opt.get("ylabel") or y)
    ax.set_title(desc,fontsize=8,color="#475563",loc="left")
    for ext in ("png","pdf","svg"):
        fig.savefig("out."+ext)
    plt.close(fig)


if __name__ == "__main__":
    raw = Path("data.csv").read_bytes()
    opts = json.loads(Path("settings.json").read_text("utf8"))
    from studio_analysis import analyse
    frame, stats, audit = analyse(raw, opts)
    draw(frame, stats, opts)
    Path("input.sha256").write_text(hashlib.sha256(raw).hexdigest(), encoding="ascii")
