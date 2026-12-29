"""Adapter for fixed, locally installed P2.5 templates. Runs only in the worker."""
import os
import csv
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

from pathways import PATHWAYS,parse_gmt
from methods import MODEL_SCRIPTS,GROUP_EFFECTS, PAIR_EFFECTS, METHODS, DESIGNS, TABULAR, MATRIX_METHODS, EVIDENCE, EXPRESSION

CORE = Path(__file__).resolve().parents[1]
SCRIPTS = {**{key:name+"_stats.py" for key,name in MODEL_SCRIPTS.items()},"joint":"contrast_sets_stats.py","expr_qc":"expression_qc_stats.py",**dict.fromkeys(PATHWAYS,"pathway_stats.py"),"games":"group_effects.py","tukey":"group_effects.py","pair_py":"paired_effect.py",
           "pair_r":"paired-effect.R","intervals":"interval_plot.py",**dict.fromkeys(DESIGNS,"design_stats.py"),
           **dict.fromkeys(MATRIX_METHODS,"matrix_stats.py"),**dict.fromkeys(EVIDENCE,"evidence_stats.py"),
           **dict.fromkeys(EXPRESSION,"expression_stats.py")}


def table(filename, columns, rows):
    with Path(filename).open("w",newline="",encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def execute_template(request,*,render=True):
    plan = request["plan"]
    method = plan["method"]
    mid = "ggpubfigs" if method=="pair_r" else "sci-figure"
    if method in PATHWAYS:
        mid = "enrichment-gseapy"
    root = CORE.parent/"mods/mods"
    if not root.is_dir():
        root = CORE/"mods"
    script = root/mid/"templates"/SCRIPTS[method]
    import mod
    cfg,_ = mod.load_config()
    if not mod.mod_enabled(mod.load_state(cfg),mid):
        raise ValueError(f"{mid} 已在科研后端禁用")
    if not script.is_file():
        raise ValueError(f"缺少 {mid} 的 P2.5 模板 {script.name}，请核对 Mods 版本")
    cols = request["source_columns"]
    data = request["rows"]
    out = Path("rendered")
    args = ["data.csv",str(out)]
    settings = dict(mod=mid,template=script.name,template_sha256=digest(script),plan=plan,
                    source_columns=cols)
    if method in GROUP_EFFECTS:
        if "view" in plan:
            args.extend(["--view",plan["view"],"--theme",plan["theme"]])
        if method=="tukey":
            args.append("--equal-var")
        if request["source_layout"]=="Long":
            args.append("--ylabel="+cols[1])
    labels = cols[-2:]
    mapped = any(not c.isascii() or len(c)>12 or c.startswith("-") for c in labels)
    if mapped:
        labels = ["A","B"]
    if method in DESIGNS+TABULAR:
        import numpy,scipy
        plot = script.with_name(script.name.replace("_stats.py","_plot.py"))
        if method=="expr_qc":
            plot = script.with_name("matrix_plot.py")
        if method in EXPRESSION:
            plot = script.with_name("evidence_plot.py")
        if method in PATHWAYS:
            if render and not mod.mod_enabled(mod.load_state(cfg),"sci-figure"):
                raise ValueError("请启用 sci-figure 绘图模板")
            plot = root/"sci-figure/templates/evidence_plot.py"
        settings.update(backend="Python",numpy=numpy.__version__,scipy=scipy.__version__)
        if render:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            if not plot.is_file():
                raise ValueError("请同步 sci-figure 的 "+plot.name)
            settings.update(plot_sha256=digest(plot),matplotlib=matplotlib.__version__)
        compute = runpy.run_path(str(script))["analyze"]
        if method=="joint":
            info = plan["joint"]
            stats = compute(cols[1:],data,info["direction"],info["top"],info["focus"],info["mask"],info["exact"])
            stats["parents"] = request["parents"]
            stats["summary"]["engine"] = request["engine"]
        elif method=="expr_qc":
            info = plan["qc"]
            stats = compute(data,request["samples"],request["engine"],info["top"],info["direction"])
            if info["batch"]:
                stats["batch"] = [info["batch"][s[0]] for s in request["samples"]]
            stats["summary"].update(contrast=request["contrast"],upstream_sha256=request["upstream_sha256"])
        elif method in PATHWAYS:
            info = plan["pathway"]
            stats = compute(method,data,parse_gmt(info["gmt"]),info["direction"])
            stats["summary"].update(library=info["library"],engine=request["engine"],
                                    contrast=request["contrast"],gmt_sha256=request["gmt_sha256"],
                                    upstream_sha256=request["upstream_sha256"])
            stats["note"] = request["contrast"]+" · "+stats["note"]
        elif method in EXPRESSION:
            from run_r import child_env
            env = child_env()
            layer = Path(os.environ.get("SCI_FIG_DE_LIB") or CORE.parent.parent/"runtime"/"p25-de")
            env["R_LIBS"] = os.pathsep.join([str(layer),cfg["r_lib"]])
            settings.update(backend="R",r_sha256=digest(script.with_name("expression.R")))
            stats = compute(method,cols,data,rscript=cfg["rscript"],env=env,design=request.get("design"))
            settings["packages"] = stats["summary"]["packages"]
        elif request["source_layout"]=="GroupedMatrix":
            stats = compute(method,cols,data,grouped=True)
        elif method in MODEL_SCRIPTS:
            import statsmodels
            settings["statsmodels"] = statsmodels.__version__
            if method in ("ols","logistic","cox"):
                if method=="logistic":
                    for name in ("logistic_validation","validation_metrics","roc_stats"):
                        settings[name+"_sha256"] = digest(script.with_name(name+".py"))
                helper = script.with_name("model_design.py")
                settings["design_sha256"] = digest(helper)
                stats = compute(method,cols,data,plan.get("options"),runpy.run_path(str(helper)))
            else:
                stats = compute(method,cols,data)
        elif method in TABULAR:
            stats = compute(method,cols,data)
        else:
            import statsmodels
            settings["statsmodels"] = statsmodels.__version__
            stats = compute(method,data)
        if method in ("two_post","three"):
            stats["factors"] = cols[:3] if method=="three" else [cols[0],"Group",""]
        out.mkdir()
        if render:
            draw_template(plot,stats,out,plt)
    elif method=="pair_r":
        from run_r import child_env
        env = child_env()
        env.update(R_LIBS=cfg["r_lib"],FIGKIT_SVG="1",FIGKIT_STATS_ONLY="0" if render else "1")
        if not Path(cfg["rscript"]).is_file():
            raise ValueError("未找到 Rscript，请检查 R 配置或选择 Python 配对分析")
        run = subprocess.run([cfg["rscript"],"--vanilla",str(script),*args,*labels],
                             env=env,capture_output=True,timeout=120)
        if run.returncode:
            raise ValueError(run.stderr.decode("utf8","replace")[-600:])
    elif not render:
        stats_only(script,method,cols,labels,request,out)
    else:
        if method=="pair_py":
            args.extend(["--labels",*labels])
        original = sys.argv
        try:
            sys.argv = [str(script),*args]
            code = runpy.run_path(str(script))["main"]()
            if code:
                raise ValueError("模板执行失败")
        finally:
            sys.argv = original
    diagnostics = []
    audit = dict(desktop_plan=plan,diagnostics=diagnostics,interval=plan["interval"],
                 comparison=False,assumptions=METHODS[method][2],input_sha256=digest("data.csv"))
    if method in TABULAR:
        from matrix_tables import tables
        prefix = "design"
        audit.update(template_result=stats,backend=settings["backend"],caution=stats["note"])
        for name,rows in zip(("estimates","comparisons"),tables(stats).values()):
            table(name+".csv",rows[0],rows[1:])
    elif method in DESIGNS:
        prefix = "design"
        diagnostics.append(dict(anova=stats["anova"]))
        if method=="mixed":
            diagnostics.append(dict(model={key:stats[key] for key in
                ("converged","random_variance","residual_variance","missing")}))
        for name,items in (("estimates",stats["groups"]),("comparisons",stats["pairs"])):
            table(name+".csv",list(items[0]),[list(v.values()) for v in items])
        audit.update(template_result=stats,backend="Python",caution=stats["note"]+
                     " 差值为第二项减第一项，全体比较 Holm 校正，95% CI 未校正。")
    elif method in GROUP_EFFECTS:
        prefix = "groups"
        stats = json.loads((out/"stats.json").read_text("utf8"))
        diagnostics.append(dict(anova=[{k:stats[k] for k in ("test","df1","df2","F","p","posthoc")}]))
        for name,items in (("estimates",stats["groups"]),("comparisons",stats["pairs"])):
            table(name+".csv",list(items[0]),[list(v.values()) for v in items])
        audit["template_result"] = stats
        if stats.get("density_omitted"):
            audit["caution"] = "样本不足 5 个，以下组省略密度轮廓 · "+" / ".join(stats["density_omitted"])
    elif method in PAIR_EFFECTS:
        if method=="pair_r":
            prefix = "paired-effect"
            with (out/"paired-effect-stats.csv").open(encoding="utf-8-sig",newline="") as fh:
                stats = next(csv.DictReader(fh))
        else:
            prefix = "paired_effect"
            stats = json.loads((out/"stats.json").read_text("utf8"))
        keys = ["n","mean_difference","ci_lower","ci_upper","t_statistic","df","p_value"]
        table("estimates.csv",["first","second",*keys],[[*cols[-2:],*[stats[k] for k in keys]]])
        table("comparisons.csv",["id","first_value","second_value","difference"],
              [[i,a,b,float(b)-float(a)] for i,a,b in data])
        audit["template_result"] = stats
        audit["caution"] = f"差值方向 · {cols[-1]} 减 {cols[-2]}，按行匹配"
        if mapped:
            audit["caution"] += f"。图中 A = {cols[-2]}，B = {cols[-1]}"
    else:
        prefix = "intervals-001"
        table("estimates.csv",request["columns"],data)
        table("comparisons.csv",["No comparisons"],[])
        audit["interval"] = data[0][4]
        audit["template_result"] = json.loads((out/"plot.json").read_text("utf8"))
    for ext in (("png","pdf","svg") if render else ()):
        shutil.copyfile(out/(prefix+"."+ext),"out."+ext)
    Path("settings.json").write_text(json.dumps(settings,ensure_ascii=False),encoding="utf8")
    audit["settings_sha256"] = digest("settings.json")
    Path("analysis.json").write_text(json.dumps(audit,ensure_ascii=False,allow_nan=False),encoding="utf8")


def draw_template(plot,stats,out,plt):
    with plt.rc_context({"text.parse_math":False,"pdf.fonttype":42,"svg.fonttype":"none",
                         "font.sans-serif":["Microsoft YaHei","DejaVu Sans"]}):
        fig = runpy.run_path(str(plot))["plot"](stats)
        for ext in ("png","pdf","svg"):
            fig.savefig(out/("design."+ext),dpi=300)
        plt.close(fig)


def stats_only(script,method,cols,labels,request,out):
    """Use the same validated computations without invoking template plot functions."""
    api = runpy.run_path(str(script))
    path = Path("data.csv")
    raw = path.read_bytes()
    out.mkdir()
    if method=="pair_py":
        pairs = api["read_pairs"](path)
        result = api["analyze_pairs"](pairs)
        payload = api["build_stats_json"](path,pairs,result,api["resolve_labels"](labels))
        (out/"stats.json").write_bytes(payload)
    elif method in GROUP_EFFECTS:
        plan = request["plan"]
        groups = api["read"](raw)
        result = api["analyze"](groups,method=="tukey")
        result.update(input_sha256=digest(path),view=plan.get("view","points"),theme=plan.get("theme","color"),
                      ylabel=cols[1] if request["source_layout"]=="Long" else "Response")
        (out/"stats.json").write_text(json.dumps(result,allow_nan=False),"utf8")
    elif method=="intervals":
        rows = api["load"](raw)
        interval = rows[0][4]
        result = dict(input_sha256=digest(path),rows=len(rows),interval=interval,
                      reference=1 if interval.startswith("Conditional OR,") else None)
        (out/"plot.json").write_text(json.dumps(result),"utf8")
    else:
        raise ValueError("未注册独立分析方法")
