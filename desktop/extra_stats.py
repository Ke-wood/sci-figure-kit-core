"""Additional omnibus and rank tests for validated P1 frames."""
import json
import math
from decimal import Decimal
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

from methods import METHODS


def welch_anova(groups):
    n = np.array([len(g) for g in groups])
    if len(groups)<2 or n.min()<2:
        raise ValueError("每组至少两个独立观测，至少两组")
    variance = np.array([np.var(g,ddof=1) for g in groups])
    if np.any(variance<=0):
        raise ValueError("Welch’s ANOVA 不接受零方差组")
    weights = n/variance
    df2 = (len(groups)**2-1)/(3*np.sum((1-weights/weights.sum())**2/(n-1)))
    test = stats.f_oneway(*groups,equal_var=False)
    if not all(map(math.isfinite,(test.statistic,test.pvalue,df2))):
        raise ValueError("Welch’s ANOVA 数值无效")
    return dict(term="Group",df=len(groups)-1,residual_df=float(df2),
                F=float(test.statistic),p=float(test.pvalue))


def rank_output(frame,request,audit,*,render=True):
    from studio_analysis import digest
    import matplotlib.pyplot as plt
    from studio_chart import export
    method = request["plan"]["method"]
    groups = list(frame.groupby("Group",sort=False))
    values = [group.Response.to_numpy() for _,group in groups]
    if len(groups)<2 or min(map(len,values))<2:
        raise ValueError("秩检验需要至少两组，每组至少两次观测")
    if len(groups)>50:
        raise ValueError("当前秩检验支持最多 50 组")
    labels = [name for name,_ in groups]
    meta = {}
    paired = method!="kruskal"
    if paired:
        mat = frame.pivot(index="Subject",columns="Group",values="Response")[labels]
        meta["subjects"] = len(mat)
    if method=="kruskal":
        test = stats.kruskal(*values)
        meta.update(df=len(values)-1,distribution="chi-square approximation")
        if min(map(len,values))<5:
            audit["caution"] = "有组少于 5 个观测，卡方近似可能不可靠。"
    elif method=="friedman":
        test = stats.friedmanchisquare(*mat.to_numpy().T)
        meta.update(df=len(values)-1,distribution="chi-square approximation")
        if len(mat)<=10 or len(values)<=6:
            audit["caution"] = "实验单位或条件较少，Friedman 的卡方近似可能不可靠。"
    else:
        raw = {(s,g):Decimal(v) for g,v,s in request["rows"]}
        delta = [float(raw[s,labels[0]]-raw[s,labels[1]]) for s in mat.index]
        nonzero = [v for v in delta if v!=0]
        if len(nonzero)<2:
            raise ValueError("Wilcoxon 至少需要两个非零配对差值")
        tied = len({abs(v) for v in nonzero})!=len(nonzero)
        mode = "exact" if not tied and len(nonzero)<=50 else "asymptotic"
        test = stats.wilcoxon(nonzero,alternative="two-sided",method=mode,correction=False)
        meta.update(nonzero=len(nonzero),excluded_zeros=len(delta)-len(nonzero),distribution=mode)
        if mode=="asymptotic" and len(nonzero)<20:
            audit["caution"] = "有效配对较少且有并列秩，正态近似可能不可靠。"
    if not all(map(math.isfinite,test)):
        raise ValueError("秩检验不可估计，请检查并列值和组间变异")
    title,_,assumptions = METHODS[method]
    audit.update(method=title,interval="Median [Q1, Q3]",assumptions=assumptions)
    audit["diagnostics"].append(dict(rank_test=[dict(statistic=float(test.statistic),
                                                       p=float(test.pvalue),**meta)]))
    quantiles = np.array([np.quantile(v,[.25,.5,.75]) for v in values])
    low,center,high = quantiles.T
    table = pd.DataFrame(dict(Group=labels,n=list(map(len,values)),median=center,Q1=low,Q3=high))
    table.to_csv("estimates.csv",index=False,encoding="utf-8-sig")
    audit["estimates_sha256"] = digest(Path("estimates.csv").read_bytes())
    if not render:
        return
    plt.rcParams.update({"font.sans-serif":["Microsoft YaHei","DejaVu Sans"],"text.parse_math":False,
                         "pdf.fonttype":42,"svg.fonttype":"none","font.size":9})
    fig,ax = plt.subplots(figsize=(max(6.5,len(labels)*.76),3.4),dpi=240,layout="constrained")
    x = np.arange(len(labels))
    if paired:
        ax.plot(x,mat.to_numpy().T,color="#6b8199",alpha=.35,marker=".",linewidth=.8)
    else:
        for i,v in enumerate(values):
            ax.scatter(i+np.linspace(-.14,.14,len(v))[np.random.default_rng(i).permutation(len(v))],
                       v,s=13,color="#548099",alpha=.55)
    ax.errorbar(x,center,yerr=[center-low,high-center],fmt="o",color="#00655c",capsize=5)
    ax.set_xticks(x,[f"{k}\n(n={len(v)})" for k,v in zip(labels,values)],rotation=35 if len(x)>6 else 0)
    ax.set_ylabel("Response")
    ax.spines[["top","right"]].set_visible(False)
    ax.set_title("Median [Q1, Q3]    ·    "+title+f"    P = {test.pvalue:.4g}",loc="left")
    export(fig)
    Path("analysis.json").write_text(json.dumps(audit,indent=2,allow_nan=False),encoding="utf8")
