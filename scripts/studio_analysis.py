"""Numerical API shared by Studio and batch projects."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from itertools import combinations

import numpy as np
import pandas as pd
import scipy
from scipy.stats import t, ttest_ind

def calculate(df, opt, diagnostics):
    x, y, group = (opt.get(k) for k in ("x", "y", "group"))
    kind, error = opt["chart"], opt["error"]
    summary = bool(opt.get("spread"))
    columns = [x, y] + ([group] if group else [])
    if summary:
        columns.append(opt["spread"])
        if opt.get("n"):
            columns.append(opt["n"])
    if kind not in ("dot", "bar", "line", "fit", "dose") or error not in ("SD", "SEM", "95% CI"):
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
    if summary and (kind in ("fit","dose") or error == "95% CI"):
        raise ValueError("汇总表支持已知 SD 或 SEM。拟合和计算置信区间需要原始观测")
    if not summary and opt.get("independent") is not True:
        raise ValueError("请确认每行代表独立实验单位。配对或重复测量数据需另行建模")
    if group and kind in ("dot", "bar"):
        raise ValueError("分组图请把组别放入 X 列，系列留空")
    numbers = [y] + ([x] if kind in ("line","fit","dose") else []) + columns[2 + bool(group):]
    df = df.copy()
    for col in numbers:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
        bad = ~np.isfinite(df[col])
        if bad.any():
            raise ValueError(f"列 {col} 第 {np.flatnonzero(bad)[0]+2} 行不是有限数字")
    if kind=="dose":
        if group or (df[x]<=0).any() or df[x].nunique()<5:
            raise ValueError("LL.4 需要单系列、至少五个不同的正剂量，不能自动删除零剂量")
        return df, dose(df,x,y,diagnostics)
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
            leverage = 1/n + dx**2/(dx@dx)
            stable = np.all(1-leverage > 1e-10)
            diagnostics.append(dict(series=label, n=n, df=n-2, slope=slope,
                intercept=b.mean()-slope*a.mean(), slope_ci=[slope-q*se,slope+q*se],
                training_rmse=np.sqrt(np.mean(residual**2)),
                loocv_rmse=np.sqrt(np.mean((residual/(1-leverage))**2)) if stable else None,
                cv_status="leave-one-out" if stable else "singular training fold"))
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



def digest(data):
    return hashlib.sha256(data).hexdigest()


def dose(df, x, y, diagnostics):
    exe = os.environ.get("STUDIO_RSCRIPT")
    if not exe:
        raise ValueError("请通过工作台或 studio_data.py 启动已配置的 R 后端")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root/"input.csv"
        df[[x,y]].to_csv(src,index=False,header=["conc","resp"])
        proc = subprocess.run([exe,"--vanilla","dose_response.R","--studio","--data",str(src),
                               "--out",tmp], capture_output=True, timeout=180)
        if proc.returncode:
            raise ValueError("LL.4 拟合失败 " + proc.stderr.decode("utf8","replace")[-400:])
        meta = json.loads((root/"fit.json").read_text("utf8"))
        if meta["input_sha256"] != digest(src.read_bytes()) or meta["n"] != len(df):
            raise ValueError("R 输入回执与分析数据不一致")
        ed = pd.read_csv(root/"ed50.csv")
        meta["effective_doses"] = ed.to_dict("records")
        meta["ed_interval"] = "relative ED, 95% delta"
        meta["messages"] = proc.stderr.decode("utf8","replace")
        diagnostics.append(meta)
        curve = pd.read_csv(root/"curve.csv")
        if len(curve)!=150 or not np.isfinite(curve).all().all() or not curve.x.is_monotonic_increasing:
            raise ValueError("R 返回的曲线不完整")
        return curve.assign(series="", n=len(df))


def comparisons(frame, opt):
    fields = ["first","second","difference","lower95","upper95","df","p","p_holm"]
    if not opt.get("compare"):
        return pd.DataFrame(columns=fields)
    if opt["chart"] not in ("dot","bar") or opt.get("spread"):
        raise ValueError("两两 Welch 检验需要独立原始分组观测")
    groups = list(frame.groupby(opt["x"],sort=False)[opt["y"]])
    if not 2 <= len(groups) <= 50 or any(len(g)<2 for _,g in groups):
        raise ValueError("需要 2 至 50 组，且每组至少两个独立观测")
    rows = []
    for (a,u),(b,v) in combinations(groups,2):
        if u.var()==v.var()==0:
            raise ValueError("两组方差同时为零，无法计算 Welch 检验")
        test = ttest_ind(u,v,equal_var=False)
        ci = test.confidence_interval()
        rows.append([a,b,u.mean()-v.mean(),ci.low,ci.high,test.df,test.pvalue])
    table = pd.DataFrame(rows,columns=fields[:-1])
    if not np.isfinite(table.iloc[:,2:]).all().all():
        raise ValueError("组间差异估计不稳定")
    ordered = table.p.sort_values()
    table["p_holm"] = (ordered*np.arange(len(table),0,-1)).cummax().clip(upper=1)
    return table


def analyse(raw, opt):
    """Persist one numerically defined analysis, independent of presentation."""
    if opt.get("design","independent")!="independent" or opt.get("paired") or opt.get("repeated"):
        raise ValueError("配对或相关观测不能使用独立样本模型")
    kind = opt["chart"]
    if kind not in ("dot","bar","line","dose","fit"):
        raise ValueError("未知图型")
    method = {"fit":"OLS","dose":"LL.4","line":"series"}.get(kind,"groups")
    interval = "pointwise mean 95% CI" if kind in ("fit","dose") else opt["error"]
    design = {k:opt.get(k) for k in ("x","y","group","spread","n","xunit","yunit",
                                    "experimental_unit","independent","compare")}
    design.update(method=method, interval=interval, missing="reject selected missing values",
                  source="summary" if opt.get("spread") else "raw",
                  structure="independent" if not opt.get("spread") else "supplied")
    data = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    import matplotlib
    versions=dict(numpy=np.__version__,pandas=pd.__version__,
                  scipy=scipy.__version__,matplotlib=matplotlib.__version__)
    engine = digest(Path(__file__).read_bytes())
    if kind=="dose":
        engine += digest(Path("dose_response.R").read_bytes())
    key = digest(json.dumps([digest(raw),design,versions,engine],sort_keys=True).encode())
    # Only a private copy of this session's last verified preview can supply a cache.
    cache = Path(".studio-reuse")
    if cache.exists():
        audit = json.loads(cache.read_text("utf8"))
        cache.unlink()
        if (audit.get("key")==key and all(
                digest(Path(name+".csv").read_bytes())==audit[name+"_sha256"]
                for name in ("estimates","comparisons"))):
            types = {"series":str}
            if method=="groups":
                types["x"]=str
            stats = pd.read_csv("estimates.csv",dtype=types,keep_default_na=False,
                                na_values={"n":[""],"lower":[""],"upper":[""]},float_precision="round_trip")
            for c in [opt["y"]] + ([] if method=="groups" else [opt["x"]]):
                data[c] = pd.to_numeric(data[c]).astype(float)
            audit.update(settings_sha256=digest(Path("settings.json").read_bytes()),reused=True)
            Path("analysis.json").write_text(json.dumps(audit,indent=2),encoding="utf8")
            return data, stats, audit
    diagnostics = []
    frame, stats = calculate(data,opt,diagnostics)
    pairs = comparisons(frame,opt)
    stats.to_csv("estimates.csv",index=False,encoding="utf-8-sig")
    pairs.to_csv("comparisons.csv",index=False,encoding="utf-8-sig")
    audit = dict(schema=2, key=key, reused=False, input_sha256=digest(raw), design=design, rows=len(data),
                 settings_sha256=digest(Path("settings.json").read_bytes()),
                 estimates_sha256=digest(Path("estimates.csv").read_bytes()),
                 comparisons_sha256=digest(Path("comparisons.csv").read_bytes()),
                 versions=versions,
                 interval=interval,method=method,diagnostics=diagnostics,
                 assumptions={"OLS":"independent homoscedastic normal errors and linear mean",
                              "LL.4":"independent homoscedastic normal errors, log-logistic mean"
                              }.get(method,"supplied errors" if opt.get("spread") else "independent observations"),
                 comparison=None if pairs.empty else dict(method="two-sided Welch",null="equal means",
                     assumptions="independent groups, approximately normal sampling means",
                     difference="first minus second",ci="unadjusted 95%",adjustment="Holm",
                     family="all pairs",tests=len(pairs),alpha=.05))
    Path("analysis.json").write_text(json.dumps(audit,indent=2,allow_nan=False),encoding="utf8")
    return frame, stats, audit
