"""Run from the isolated figkit interpreter, in a fresh temporary directory."""
import csv
import json
import math
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"scripts"))
sys.path.insert(0,str(HERE))
from methods import validate_plan, COMPARE, MATCHED, RANK, METHODS, TEMPLATES


def execute(request, *, render=True):
    plan = request["plan"]
    validate_plan(plan)
    method = plan["method"]
    paired = method in MATCHED
    factor = method=="factorial"
    xy = method in ("fit","dose")
    with open("data.csv","w",encoding="utf-8-sig",newline="") as fh:
        writer = csv.writer(fh)
        if method=="joint":
            writer.writerow(["Feature",*[f"{n} {k}" for n in request["columns"][1:]
                                           for k in ("log2FC","q","lower95","upper95","status")]])
            for feature,*cells in request["rows"]:
                writer.writerow([feature,*[v for cell in cells for v in cell]])
        else:
            writer.writerow(request["columns"])
            writer.writerows(request["rows"])
    if method in TEMPLATES:
        from mod_analysis import execute_template
        execute_template(request,render=render)
        return
    from studio_analysis import analyse
    from studio_chart import draw
    if method=="dose":
        from run_r import child_env
        import mod
        cfg,_ = mod.load_config()
        env = child_env()
        os.environ.clear()
        os.environ.update(env, STUDIO_RSCRIPT=cfg["rscript"], R_LIBS=cfg["r_lib"])
        adapter = Path("drc/templates/dose_response.R")
        for root in (HERE.parent.parent/"mods/mods",HERE.parent/"mods"):
            if (root/adapter).is_file():
                shutil.copyfile(root/adapter,"dose_response.R")
                break
        else:
            raise ValueError("未找到 drc 适配器")
    opt = dict(x=request["columns"][0],y="Y" if xy else "Response",
               chart=method if xy else "heat" if factor else "dot",
               group="Factor B" if factor else "", subject="Subject" if paired else "",
               compare=method in COMPARE,annotation=plan["annotation"],independent=not paired,
               design=("paired" if len(set(r[0] for r in request["rows"]))==2 else "repeated")
                      if paired else "factorial" if factor else "independent",
               experimental_unit=plan["unit"],error="SD" if method in RANK else plan["interval"],english=True)
    if xy or request["source_layout"]=="Long":
        opt.update(xlabel=request["source_columns"][0],ylabel=request["source_columns"][1])
    Path("settings.json").write_text(json.dumps(opt,ensure_ascii=False),encoding="utf8")
    frame,stats,audit = analyse(Path("data.csv").read_bytes(),opt)
    audit["desktop_plan"] = plan
    if method=="oneway":
        from scipy.stats import f_oneway
        groups = [g["Response"] for _,g in frame.groupby("Group",sort=False)]
        if len(groups)<2 or min(map(len,groups))<2 or not any(g.nunique()>1 for g in groups):
            raise ValueError("One-way ANOVA 需要至少两组、每组至少两行且残差方差非零")
        result = f_oneway(*groups)
        if not all(math.isfinite(v) for v in result):
            raise ValueError("F 检验数值无效")
        audit["diagnostics"].append(dict(anova=[dict(term="Group",df=len(groups)-1,
            residual_df=len(frame)-len(groups),F=float(result.statistic),p=float(result.pvalue))]))
        audit["assumptions"]="Independent groups, normal errors, equal variance"
    if method=="welch_anova":
        from extra_stats import welch_anova
        groups = [g.Response.to_numpy() for _,g in frame.groupby("Group",sort=False)]
        audit["diagnostics"].append(dict(anova=[welch_anova(groups)]))
        audit["assumptions"]=METHODS[method][2]
    if method in RANK:
        from extra_stats import rank_output
        opt["error"]="IQR"
        Path("settings.json").write_text(json.dumps(opt,ensure_ascii=False),encoding="utf8")
        from studio_analysis import digest
        audit["settings_sha256"]=digest(Path("settings.json").read_bytes())
        rank_output(frame,request,audit,render=render)
    elif render:
        draw(frame,stats,opt,audit)
    if not render:
        Path("analysis.json").write_text(json.dumps(audit,allow_nan=False),encoding="utf8")
        return
    for filename in ("analysis.json","estimates.csv","comparisons.csv","out.png","out.pdf","out.svg"):
        if not Path(filename).stat().st_size:
            raise ValueError("缺少分析输出 " + filename)


if __name__=="__main__":
    try:
        execute(json.loads(Path("request.json").read_text("utf8")),render="--analysis-only" not in sys.argv)
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
