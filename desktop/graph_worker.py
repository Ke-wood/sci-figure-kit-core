"""Long-lived drawing process. Receives only local workspace paths from Qt."""
import json
from pathlib import Path
import runpy
import sys
from functools import lru_cache

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/"scripts")]

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import colors
from matplotlib.collections import PathCollection
from matplotlib.text import Text
from methods import MODEL_SCRIPTS,GROUP_EFFECTS,PAIR_EFFECTS,RANK,validate_plan,DESIGNS,MATRIX_METHODS,TABULAR
from graph_style import COLORS,validate_style
from fine_render import apply_fine
from canvas_artists import prepare,write_map
from press import PROFILES,physical,INDEPENDENT
from publication_render import configure,check_layout,descriptive,typography


@lru_cache(maxsize=2)
def template(name):
    core = HERE.parent
    root = core.parent/"mods/mods"
    if not root.is_dir():
        root = core/"mods"
    return runpy.run_path(str(root/"sci-figure/templates"/name))


def figure(folder,style,editing=False):
    request = json.loads((folder/"request.json").read_text("utf8"))
    audit = json.loads((folder/"analysis.json").read_text("utf8"))
    plan = request["plan"]
    validate_plan(plan)
    if audit["desktop_plan"]!=plan:
        raise ValueError("统计结果与参数不一致")
    method = plan["method"]
    if method in TABULAR:
        name = "matrix_plot.py" if method in MATRIX_METHODS+("expr_qc",) else "evidence_plot.py"
        if method in MODEL_SCRIPTS:
            name = MODEL_SCRIPTS[method]+"_plot.py"
        if method=="joint":
            name = "contrast_sets_plot.py"
        options = {}
        if "sample_groups" in audit["template_result"]:
            options["colors"] = style.get("fine",{}).get("colors")
        return template(name)["plot"](audit["template_result"],style["theme"],style["view"],style["grid"],**options)
    if method in DESIGNS:
        return template("design_plot.py")["plot"](audit["template_result"],style["theme"],
                                                   style.get("fine",{}).get("colors"))
    if method in GROUP_EFFECTS:
        group = template("group_effects.py")
        data = group["read"]((folder/"data.csv").read_bytes())
        stats = audit["template_result"]
        if list(data)!=[s["group"] for s in stats["groups"]]:
            raise ValueError("原始数据和估计结果的组别不匹配")
        args = (data,stats,None,stats["ylabel"],style["view"],style["theme"])
        overrides = style.get("fine",{}).get("colors")
        layers = style.get("fine",{}).get("layers")
        placements = style.get("fine",{}).get("native",{}).get("groups",{})
        options = {"placements":placements} if any("wing" in s.get("density",{}) for s in placements.values()) else {}
        fig = group["plot"](*args,group_colors=overrides,layers=layers,**options)
        extra = style.get("fine",{}).get("native",{}).get("extra",[])
        if extra:
            from native_render import duplicate,repeated_error
            values = [[g["group"],data[g["group"]],g["mean"],[g["low"],g["high"]]] for g in stats["groups"]]
            duplicate(fig.axes[0],style,values,group["THEMES"][style["theme"]])
            if any(repeated_error(extra,n) for n in data):
                shown = [repeated_error(extra,n) or "no_error" not in (layers or {}).get(n,[]) for n in data]
                fig.axes[0].set_title("A    Custom layers   /   Mean (95% t CI)"+("" if all(shown) else " where shown"),loc="left")
        return fig
    if method=="intervals":
        intervals = template("interval_plot.py")
        rows = intervals["load"]((folder/"data.csv").read_bytes())
        return intervals["render"](rows,None,audit["template_result"]["reference"])
    if method in PAIR_EFFECTS:
        from graph_special import paired
        return paired(request,audit)
    if method in RANK:
        from graph_special import rank
        return rank(request,audit,folder)
    from studio_chart import from_snapshot
    kind = style.get("fine",{}).get("spread") if method in INDEPENDENT else None
    def summary(groups,kind):
        import csv
        result = template("interval_display.py")["summarize"](groups,kind)
        with (folder/"display_intervals.csv").open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Group","N","Mean","Lower","Upper","Display","Resamples","Base seed"])
            for name,values,mean,err in result:
                lo,hi = err if isinstance(err,list) else (mean-err,mean+err)
                writer.writerow([name,len(values),mean,lo,hi,kind,2000 if kind=="Bootstrap" else "",
                                 42 if kind=="Bootstrap" else ""])
        return result
    draw = None
    fine = style.get("fine",{})
    if method in INDEPENDENT and (editing or fine.get("layers") or fine.get("native",{}).get("groups") or fine.get("native",{}).get("extra")):
        from native_render import grouped
        draw = grouped(style,template("series_plot.py")["draw"])
    return from_snapshot(request,audit,folder,style["view"] if style["view"] in ("dot","bar") else None,
                         display=kind,summarize=summary,draw_groups=draw)


def decorate(fig,style,group=False,matrix=False):
    stroke,marker,font = [style[k]/100 for k in ("stroke","marker","font")]
    theme = COLORS[style["theme"]]
    palette = dict(zip(("#0072b2","#d55e00","#009e73","#cc79a7","#e69f00","#56b4e9"),theme))
    palette.update({"#137e78":theme[2],"#064f54":theme[2]})

    def recolor(c):
        if isinstance(c,str) and c in ("none","auto"):
            return c
        rgba = colors.to_rgba(c)
        target = None if group or matrix else palette.get(colors.to_hex(rgba))
        return colors.to_rgba(target,rgba[3]) if target else c

    if style["title"].strip():
        if fig.get_layout_engine() is None:
            fig.subplots_adjust(top=.81)
        fig.suptitle(style["title"],fontsize=11,weight="bold",parse_math=False,wrap=True)
    for ax in fig.axes:
        if ax.get_label()=="<colorbar>":
            continue
        heat = bool(ax.images)
        if matrix and heat:
            continue
        if heat:
            import numpy as np
            image = ax.images[0]
            image.set_cmap({"mono":"Greys","muted":"viridis","color":"cividis"}[style["theme"]])
            cells = image.get_array()
            for text in ax.texts:
                x,y = map(int,text.get_position())
                rgb = np.array(image.cmap(image.norm(cells[y,x]))[:3])
                linear = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
                text.set_color("black" if linear @ [.2126,.7152,.0722]>.18 else "white")
            if style["grid"]:
                ax.set_xticks(np.arange(cells.shape[1]-1)+.5,minor=True)
                ax.set_yticks(np.arange(cells.shape[0]-1)+.5,minor=True)
                ax.tick_params(which="minor",length=0)
                ax.grid(which="minor",color="white",linewidth=.7*stroke)
            continue
        if not style["grid"]:
            ax.grid(False)
        elif not matrix and not any(line.get_visible() for line in ax.get_xgridlines()+ax.get_ygridlines()):
            ax.set_axisbelow(True)
            ax.grid(axis="y",color="#e2e6e9",linewidth=.5)
        for line in ax.lines:
            line.set_color(recolor(line.get_color()))
            line.set_linewidth(line.get_linewidth()*stroke)
            line.set_markersize(line.get_markersize()*marker)
        for patch in ax.patches:
            patch.set_facecolor(recolor(patch.get_facecolor()))
            patch.set_edgecolor(recolor(patch.get_edgecolor()))
            patch.set_linewidth(patch.get_linewidth()*stroke)
        for col in ax.collections:
            if col.get_array() is None:
                for get,setter in ((col.get_facecolors,col.set_facecolors),(col.get_edgecolors,col.set_edgecolors)):
                    values = get()
                    if len(values):
                        setter([recolor(c) for c in values])
            if isinstance(col,PathCollection):
                col.set_sizes(col.get_sizes()*marker**2)
            col.set_linewidth([v*stroke for v in col.get_linewidths()])
    for text in fig.findobj(Text):
        text.set_parse_math(False)
        text.set_fontsize(text.get_fontsize()*font)


def fit_cluster_labels(fig):
    import math
    fig.canvas.draw()
    ax = fig.axes[0]
    labels = ax.get_yticklabels()
    height = max(t.get_window_extent().height for t in labels)
    rows = fig.matrix_rows
    step = max(1,math.ceil(len(rows)/32),math.ceil(len(rows)*(height+1)/max(1,ax.bbox.height)))
    if step>1:
        ax.set_yticks(range(0,len(rows),step),rows[::step])
        fig._supxlabel.set_text(f"n = {len(rows)}  /  label step {step}  /  full order in result tables")


def named_style(folder,style):
    """Apply the profile by group identity before constructing the data artists."""
    from copy import deepcopy
    key = style.get("fine",{}).get("press",{}).get("profile")
    if not key or style["theme"]=="mono":
        return style
    if (folder/"description.json").exists():
        names = [r[0] for r in json.loads((folder/"description.json").read_text("utf8"))["groups"]]
    else:
        request = json.loads((folder/"request.json").read_text("utf8"))
        if request["plan"]["method"] not in GROUP_EFFECTS+INDEPENDENT:
            return style
        names = list(dict.fromkeys(str(r[0]) for r in request["rows"]))
    style = deepcopy(style)
    palette = PROFILES[key]["palette"]
    colors = style["fine"].setdefault("colors",{})
    for i,name in enumerate(names):
        colors.setdefault(name,palette[i%len(palette)])
    return style


def render(folder,style,preview=None,*,panel_mm=None,output="",numbered=False,crop=False,probe=False,shared=None,linked=None,renderer=None,editing=False):
    validate_style(style)
    base_style = style
    style = named_style(folder,style)
    prior_figures = set(plt.get_fignums())
    try:
        with plt.rc_context({"text.parse_math":False,"pdf.fonttype":42,"svg.fonttype":"none",
                             "font.sans-serif":["Microsoft YaHei","DejaVu Sans"]}):
            if (folder/"description.json").exists():
                data = json.loads((folder/"description.json").read_text("utf8"))
                kind = style.get("fine",{}).get("spread")
                if kind:
                    data["groups"] = template("interval_display.py")["summarize"](data["groups"],kind)
                    data["error"] = kind
                dist = template("group_effects.py")["distribution"] if style.get("fine",{}).get("layers") or data["chart"] in ("box","violin","raincloud") else None
                composition = style.get("fine",{}).get("composition")
                if composition:
                    from composition import default_group
                    if composition.get("detail")=="break" and (shared or linked or probe or style["fine"].get("axes")):
                        raise ValueError("断轴需使用独立自动范围，请先解除共享或手动范围")
                    fig = template("series_plot.py")["plot"](data,style,COLORS[style["theme"]],default_group)
                else:
                    fig = descriptive(data,style,dist)
                audit = {"desktop_plan":{"method":"describe"}}
            else:
                fig = figure(folder,style,editing) if editing else figure(folder,style)
                audit = json.loads((folder/"analysis.json").read_text("utf8"))
            publication = physical(style)
            method = audit["desktop_plan"]["method"]
            decorate(fig,style,method in GROUP_EFFECTS+DESIGNS+("describe",),method in TABULAR)
            if panel_mm:
                fig.set_size_inches(panel_mm[0]/25.4,panel_mm[1]/25.4)
                method = audit["desktop_plan"]["method"]
                if method in PAIR_EFFECTS:
                    fig.subplots_adjust(left=min(.28,max(.075,14/panel_mm[0])),
                                        bottom=min(.55,max(.255,.15+(publication.get("font_pt",7)*.85+3)/panel_mm[1])),
                                        wspace=max(.28,42/panel_mm[0]))
                if numbered and method in GROUP_EFFECTS+PAIR_EFFECTS:
                    for ax in fig.axes:
                        title = ax.get_title(loc="left")
                        if title.startswith(("A  ","B  ")):
                            ax.set_title(title[1:].lstrip(),loc="left")
            configure(fig,publication)
            warning = apply_fine(fig,style.get("fine",{}),audit)
            typography(fig,publication)
            method = audit["desktop_plan"]["method"]
            fig.set_dpi(144)
            if hasattr(fig,"matrix_rows"):
                fit_cluster_labels(fig)
            fine = style.setdefault("fine",{})
            if shared is not None:
                from matplotlib.ticker import FixedLocator
                low,high,ticks = shared
                fig.axes[0].set_ylim(low,high)
                fig.axes[0].yaxis.set_major_locator(FixedLocator(ticks))
            from page_axes import numeric,apply
            if linked:
                warning = " · ".join(filter(None,[warning,apply(fig.axes[0],linked)]))
            if "press" in fine:
                cfg = fine["press"]
                palette = PROFILES.get(cfg["profile"]) if style["theme"]!="mono" else None
                template("journal_render.py")["arrange"](fig,cfg,palette,fine)
            if probe=="compare":
                if len(fig.axes)!=1 or "y" not in numeric(fig.axes[0]):
                    raise ValueError("统一比较仅支持单个线性 Y 轴")
                ax = fig.axes[0]
                return ([t.get_text() for t in ax.get_xticklabels()],numeric(ax)["y"])
            if probe=="xy":
                return numeric(fig.axes[0])
            if linked:
                for axis,(lo,hi,_,_) in linked.items():
                    if tuple(getattr(fig.axes[0],"get_"+axis+"lim")())!=(lo,hi):
                        raise ValueError("智能排版需要更多空间，请放宽轴范围")
            if probe:
                return fig.axes[0].get_ylim()
            if shared is not None and fig.axes[0].get_ylim()[1]>high:
                raise ValueError("共享 Y 轴无法容纳显著性标注，请增大分图高度或取消共享")
            if renderer is not None:
                from hybrid import capture
                source = data if method=="describe" else json.loads((folder/"request.json").read_text("utf8"))
                extra = capture(renderer,fig,source,audit)
                fine["hybrid"] = [*fine.get("hybrid",[]),*extra]
                base_style.setdefault("fine",{})["hybrid"] = fine["hybrid"]
            if fine.get("hybrid"):
                from hybrid import paint
                paint(fig,fine["hybrid"])
            from native_render import bind_pairs
            pairs = bind_pairs(fig,method)
            prepared = prepare(fig,method,dict(style.get("fine",{}),_matrix_view=style["view"]))
            if method in INDEPENDENT+GROUP_EFFECTS:
                from native_render import finish
                finish(fig,fine,style["title"].strip())
            if preview or panel_mm:
                fig.canvas.print_png(folder/"preview.png",pil_kwargs={"compress_level":1})
                from preflight import inspect_render
                inspect_render(fig,folder,style,audit)
                layout = check_layout(fig,publication)
                warning = " · ".join(filter(None,[warning,layout]))
                if panel_mm:
                    ax = fig.axes[0]
                    info = dict(bounds=list(ax.get_position().bounds),limits=numeric(ax),
                                ticks={k:list(map(float,getattr(ax,"get_"+k+"ticks")())) for k in numeric(ax)})
                    (folder/"axes.json").write_text(json.dumps(info),"utf8")
                    if not output:
                        return warning
                else:
                    (folder/"pairs.json").write_text(json.dumps(pairs),"utf8")
                    write_map(fig,method,prepared,folder/"hits.json")
                    if editing:
                        from native_geometry import handles
                        handles(fig,folder)
                    if not preview():
                        return
                fig.set_layout_engine("none")
            formats = (output,"png") if crop and output!="png" else (output,)
            for ext in (formats if panel_mm else ("png","pdf","svg")):
                if ext=="svg":
                    from svg_semantics import mark,link
                    mark(fig)
                fig.savefig(folder/("out."+ext),dpi=publication.get("dpi",300))
                if ext=="svg":
                    link(folder/"out.svg",method,dict(groups=data["groups"],error=data["error"]) if method=="describe" else audit)
            return warning
    finally:
        for number in set(plt.get_fignums())-prior_figures:
            plt.close(number)


def preview_ready():
    print('{"preview":true}',flush=True)
    return sys.stdin.readline().strip()=="export"


if __name__=="__main__":
    for line in sys.stdin:
        try:
            message = json.loads(line)
            if message.get("warm"):
                if message["warm"] in GROUP_EFFECTS:
                    template("group_effects.py")
                continue
            warning = render(Path(message["folder"]),message["style"],preview_ready,editing=message.get("editing",False))
            response = {"ok":True,"warning":warning or ""}
        except Exception as exc:
            response = {"ok":False,"error":str(exc)[:350]}
        print(json.dumps(response),flush=True)
