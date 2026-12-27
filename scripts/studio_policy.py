"""Local, explainable recommendations. No data is sent to a service."""
from pathlib import Path
import json
import tempfile

import workbench as wb

CHARTS = {"分组点图":"dot","分组柱图":"bar","时间 / 剂量折线":"line","线性回归":"fit",
          "剂量反应 LL.4":"dose","矩阵热图":"heat","分面点图":"panels"}
DOMAINS = {"通用":"general","时间序列":"time","定量回归":"regression","剂量反应":"dose","因素矩阵":"matrix"}
PREFS = ("chart","palette","mono","single","grid","english","heat_lines","mono_single","english_axes")
ORDER = {"general":("dot","bar","line","panels","heat","fit","dose"),
         "time":("line","panels","dot"), "regression":("fit","line"),
         "dose":("dose","line","dot"), "matrix":("heat","panels")}


def profile_path():
    return Path(wb.wb_root(wb.mod.load_config()[0]))/"studio-preferences.json"


def preferences(values):
    result = {}
    for k in PREFS:
        if k not in values:
            continue
        v = values[k]
        if k=="chart" and v in CHARTS.values() or k=="palette" and v in ("teal","okabe"):
            result[k]=v
        elif k not in ("chart","palette") and isinstance(v,bool):
            result[k]=v
    return result


def load_defaults(path=None):
    p = path or profile_path()
    if not p.exists():
        return {}
    data = json.loads(p.read_text("utf8"))
    if not isinstance(data,dict):
        raise ValueError("默认设置需要 JSON 对象")
    return preferences(data)


def save_defaults(values,path=None):
    wb.write_json(str(path or profile_path()),preferences(values))


def availability(need_r):
    cfg,_ = wb.mod.load_config()
    py = cfg["figkit_python"]
    rc,_ = wb.mod.run([py,"-c","import scipy.stats, numpy, pandas, matplotlib.pyplot"],timeout=35)
    if rc:
        return {"figkit":False,"drc":False}
    ok = False
    if need_r and (Path(__file__).resolve().parents[1]/"mods/drc/templates/dose_response.R").exists():
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp)/"probe.R"
            script.write_text('stopifnot(all(vapply(c("drc","jsonlite","digest"),requireNamespace,logical(1),quietly=TRUE)))',encoding="utf8")
            rc,_=wb.mod.run([cfg["rscript"],"--vanilla",str(script)],timeout=35,env_extra={"R_LIBS":cfg["r_lib"]})
            ok = rc==0
    return {"figkit":True,"drc":ok}


def recommend(rows, opts, personal=None, project=None, manual=None, available=None):
    """A request may reorder eligible choices, never add an ineligible one."""
    import pandas as pd
    from studio_analysis import prepare
    df = pd.DataFrame(rows[1:],columns=rows[0])
    domain=opts.get("domain","general")
    order=list(dict.fromkeys(ORDER.get(domain,())+ORDER["general"]))
    blocked={}
    valid=[]
    for chart in order:
        choice=dict(opts,chart=chart)
        try:
            prepare(df,choice)
        except ValueError as exc:
            blocked[chart]=str(exc)
        else:
            valid.append(chart)
    if available is None:
        available=availability("dose" in valid) if valid else {}
    for chart in valid.copy():
        if not available.get("figkit") or (chart=="dose" and not available.get("drc")):
            blocked[chart]="绘图环境不可用" if not available.get("figkit") else "需可用的 R、drc 及剂量模板"
            valid.remove(chart)
    if domain=="general" and opts.get("x") in df and df[opts["x"]].nunique()>8 and "line" in valid:
        valid.insert(0,valid.pop(valid.index("line")))
    source="domain"
    for origin,preferred in [("personal",(personal or {}).get("chart")),
                             ("project",(project or {}).get("chart")),("manual",manual)]:
        if preferred in valid:
            valid.insert(0,valid.pop(valid.index(preferred)))
            source=origin
    if manual and manual not in valid:
        raise ValueError(blocked.get(manual,"未识别的图型"))
    return dict(choices=valid,excluded=blocked,source=source if valid else None,domain=domain,
                available=available)


def resolve(rows, opts, personal=None, project=None, manual=None, available=None):
    personal=preferences(personal or {})
    settings={"error":"SEM","group":"","grid":True,"heat_lines":False,**personal,**(project or {}),**opts}
    result=recommend(rows,settings,personal,project,manual,available)
    if not result["choices"]:
        raise ValueError("；".join(dict.fromkeys(result["excluded"].values())))
    settings.update(chart=result["choices"][0],selection=result["source"])
    return settings
