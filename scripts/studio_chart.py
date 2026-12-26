# figwork: data=data.csv
# figwork: size=nature2
# figwork: dpi=300
# figwork: out=out.png
# figwork: vector=pdf,svg
"""Standalone renderer copied into each Studio project."""
from pathlib import Path
import hashlib
import io
import re
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t


def calculate(df, opt):
    x, y, group = (opt.get(k) for k in ("x", "y", "group"))
    kind, error = opt["chart"], opt["error"]
    summary = bool(opt.get("spread"))
    columns = [x, y] + ([group] if group else [])
    if summary:
        columns.append(opt["spread"])
        if opt.get("n"):
            columns.append(opt["n"])
    if kind not in ("dot", "bar", "line", "fit") or error not in ("SD", "SEM", "95% CI"):
        raise ValueError("未知图型或误差类型")
    if len(set(columns)) != len(columns) or not set(columns) <= set(df):
        raise ValueError("请为每个角色指定不同的有效列")
    if not len(df) or df[columns].apply(lambda s: s.str.strip().eq("").any()).any():
        raise ValueError("选中列存在空值，请先检查数据")
    spread = re.split(r"[\s._-]+", opt["spread"].strip().upper())[-1] if summary else ""
    spread = {"标准差":"SD","标准误":"SEM"}.get(spread,spread)
    if spread in ("SD","SEM") and spread != error:
        raise ValueError("误差类型与列名不一致，请核对 SD 或 SEM")
    if not summary and opt.get("n"):
        raise ValueError("原始数据自动计算 n，请清空样本量列")
    if summary and (kind == "fit" or error == "95% CI"):
        raise ValueError("汇总表支持已知 SD 或 SEM。拟合和计算置信区间需要原始观测")
    if not summary and not opt.get("independent"):
        raise ValueError("请确认每行代表独立实验单位。配对或重复测量数据需另行建模")
    if group and kind in ("dot", "bar"):
        raise ValueError("分组图请把组别放入 X 列，系列留空")
    numbers = [y] + ([x] if kind in ("line","fit") else []) + columns[2 + bool(group):]
    df = df.copy()
    for col in numbers:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
        bad = ~np.isfinite(df[col])
        if bad.any():
            raise ValueError(f"列 {col} 第 {np.flatnonzero(bad)[0]+2} 行不是有限数字")
    rows = []
    for label, sub in (df.groupby(group, sort=False) if group else [("", df)]):
        if kind == "fit":
            a, b = sub[x].to_numpy(), sub[y].to_numpy()
            n = len(a)
            if n < 3 or np.ptp(a) == 0:
                raise ValueError(f"{label} 线性拟合至少需要三行且 X 不能恒定")
            dx = a - a.mean()
            slope = dx @ (b - b.mean()) / (dx @ dx)
            residual = b - b.mean() - slope * dx
            sigma = np.linalg.norm(residual) / np.sqrt(n - 2)
            q = t.ppf(.975, n - 2)
            se = sigma / np.sqrt(dx @ dx)
            for pos in np.linspace(a.min(), a.max(), 100):
                mean = b.mean() + slope * (pos - a.mean())
                half = q * sigma * np.sqrt(1/n + (pos-a.mean())**2/(dx@dx))
                rows.append(dict(series=label, x=pos, n=n, mean=mean, lower=mean-half,
                                 upper=mean+half, slope=slope, slope_low=slope-q*se,
                                 slope_high=slope+q*se))
            continue
        for pos, block in sub.groupby(x, sort=kind=="line"):
            vals = block[y]
            if summary:
                if len(block) != 1:
                    raise ValueError(f"{label} {pos} 有多条汇总值，不能直接二次平均")
                n = block[opt["n"]].iloc[0] if opt.get("n") else None
                half = block[opt["spread"]].iloc[0]
                if half < 0 or (n is not None and (n < 2 or int(n) != n)):
                    raise ValueError("误差不能为负，提供的 n 应为至少 2 的整数")
            else:
                n = len(vals)
                half = np.nan
                if n > 1:
                    half = vals.std() if error=="SD" else vals.sem()
                    if error=="95% CI":
                        half *= t.ppf(.975, n-1)
            mean = vals.mean()
            rows.append(dict(series=label, x=pos, n=n, mean=mean, lower=mean-half, upper=mean+half))
    result = pd.DataFrame(rows)
    valid = result.n.ne(1)
    if not np.isfinite(result["mean"]).all() or not np.isfinite(result.loc[valid,["lower","upper"]]).all().all():
        raise ValueError("估计值或区间溢出，请核对数值范围")
    return df, result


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
    desc = "均值逐点 95% CI (OLS)" if kind=="fit" else "均值 ± "+opt["error"]
    if kind!="fit" and opt["error"]=="95% CI":
        desc = "均值及 95% t CI"
    if stats.n.isna().any():
        desc += "   n 未提供"
    elif (stats.n==1).any():
        desc += "   n=1 无法估计误差"
    if kind=="fit" and np.allclose(stats.upper,stats.lower,rtol=1e-13,atol=0):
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
            if kind=="fit":
                ax.scatter(raw[x], raw[y], color=c, marker=marker, s=10, alpha=.7, linewidths=0)
                ax.fill_between(s.x,s.lower,s.upper,color=c,alpha=.16,linewidth=0)
                ax.plot(s.x,s["mean"],color=c,lw=1,label=name,ls=["-","--",":","-.","--",":"][i])
            else:
                ax.errorbar(s.x,s["mean"],yerr=(s.upper-s.lower)/2,fmt=marker+"-",color=c,
                            ms=3,lw=1,capsize=2,label=name)
    if kind in ("fit","line"):
        ax.legend(frameon=False,fontsize=7,loc="upper left",bbox_to_anchor=(1,1))
    ax.set(xlabel=opt.get("xlabel") or x,ylabel=opt.get("ylabel") or y)
    ax.set_title(desc,fontsize=8,color="#475563",loc="left")
    for ext in ("png","pdf","svg"):
        fig.savefig("out."+ext)
    plt.close(fig)


if __name__ == "__main__":
    raw = Path("data.csv").read_bytes()
    opts = json.loads(Path("settings.json").read_text("utf8"))
    data = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame, stats = calculate(data, opts)
    stats.to_csv("estimates.csv", index=False, encoding="utf-8-sig")
    import scipy
    audit = dict(input_sha256=hashlib.sha256(raw).hexdigest(),
                 settings_sha256=hashlib.sha256(Path("settings.json").read_bytes()).hexdigest(),
                 estimates_sha256=hashlib.sha256(Path("estimates.csv").read_bytes()).hexdigest(),
                 versions=dict(numpy=np.__version__,pandas=pd.__version__,
                               scipy=scipy.__version__,matplotlib=matplotlib.__version__),
                 interval="pointwise OLS mean 95% CI" if opts["chart"]=="fit" else opts["error"],
                 method="OLS" if opts["chart"]=="fit" else "supplied" if opts.get("spread") else "independent")
    Path("analysis.json").write_text(json.dumps(audit,indent=2),encoding="utf8")
    draw(frame, stats, opts)
    Path("input.sha256").write_text(hashlib.sha256(raw).hexdigest(), encoding="ascii")
