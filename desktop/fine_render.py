"""Apply presentation overrides to artists from a saved analysis."""
from matplotlib.collections import PathCollection, PolyCollection
from matplotlib.container import BarContainer, ErrorbarContainer
from graph_axes import apply_axis
from methods import MODEL_SCRIPTS
from graph_style import dimensions
from methods import GROUP_EFFECTS


def group_colors(ax, colors):
    names = [t.get_text().rsplit("\n(n=",1)[0] for t in ax.get_xticklabels()]
    dots = [c for c in ax.collections if isinstance(c,PathCollection)]
    for i,name in enumerate(names):
        if name not in colors:
            continue
        color = colors[name]
        if len(dots)==len(names):
            dots[i].set_facecolor(color)
            if len(dots[i].get_edgecolors()):
                dots[i].set_edgecolor(color)
        for bars in ax.containers:
            if isinstance(bars,BarContainer) and len(bars)==len(names):
                bars[i].set_edgecolor(color)



def intervals(ax,f,names):
    width = f.get("width",100)/100
    for item in ax.containers:
        if not isinstance(item,ErrorbarContainer):
            continue
        _,caps,bars = item.lines
        for cap in caps:
            if "cap" in f:
                cap.set_markersize(2*f["cap"])
            cap.set_markeredgewidth(cap.get_markeredgewidth()*width)
            if "ink" in f:
                cap.set_markeredgecolor(f["ink"])
        for bar in bars:
            bar.set_linewidth(bar.get_linewidths()*width)
            if "line" in f:
                bar.set_linestyle(f["line"])
            if "ink" in f:
                bar.set_color(f["ink"])
    for line in ax.lines:
        gid = line.get_gid() or ""
        if not gid.startswith(("ci-point-","ci-horizontal-")):
            continue
        if names:
            name = names[int(gid.split("-")[-1])]
            if name in f.get("colors",{}):
                line.set_color(f["colors"][name])
        if gid.startswith("ci-horizontal-"):
            line.set_linewidth(line.get_linewidth()*width)
            line.set_linestyle(f.get("line","solid"))
            if "ink" in f:
                line.set_color(f["ink"])
            if f.get("cap"):
                line.set_marker("|")
                line.set_markersize(2*f["cap"])
                line.set_markeredgewidth(width)
    for t in ax.texts:
        if names and getattr(t,"arrow_patch",None):
            arrow = t.arrow_patch
            name = names[int(t.xy[1])]
            arrow.set_color(f.get("ink",f.get("colors",{}).get(name,arrow.get_edgecolor())))
            arrow.set_linewidth(arrow.get_linewidth()*width)
            arrow.set_linestyle(f.get("line","solid"))


def annotations(fig,f,audit):
    method = audit["desktop_plan"]["method"]
    ax = fig.axes[0]
    if method in GROUP_EFFECTS and f.get("posthoc"):
        ax = fig.axes[1]
        for i,pair in enumerate(audit["template_result"]["pairs"]):
            p = pair["p_adjusted"]
            fig.__dict__.setdefault("sf_pairs",{})[f"sig-pair-{i}"] = (pair["left"],pair["right"])
            ax.annotate(f"adj. p = {p:.3g}",(.5,i),xycoords=("axes fraction","data"),
                        xytext=(f.get("offset",0),5+f.get("rise",0)),textcoords="offset points",
                        ha="center",va="bottom",fontsize=7,annotation_clip=True,gid=f"sig-pair-{i}",
                        bbox=dict(facecolor="white",edgecolor="none",pad=.3,alpha=.85))
        return
    lo,hi = ax.get_ylim()
    extra = 0
    for obj in [*ax.lines,*ax.texts]:
        gid = obj.get_gid() or ""
        if not gid.startswith("sig-"):
            continue
        _,kind,index = gid.split("-")
        delta = f.get("rise",0)
        if kind!="letter":
            delta += int(index)*f.get("spacing",0)
        dy = (hi-lo)*delta/100
        extra = max(extra,dy)
        if kind=="bracket":
            obj.set_ydata([y+dy for y in obj.get_ydata()])
        else:
            x,y = obj.get_position()
            obj.set_position((x+f.get("offset",0)/100,y+dy))
            obj.set_clip_on(True)
            obj.set_clip_path(ax.patch)
    if extra:
        ax.set_ylim(lo,hi+extra)


def apply_fine(fig,f,audit):
    method = audit["desktop_plan"]["method"]
    if f and method in (*MODEL_SCRIPTS,"joint"):
        for axis in fig.axes:
            intervals(axis,f,[])
            for band in axis.collections:
                if isinstance(band,PolyCollection) and band.get_gid()=="confidence-band":
                    if "opacity" in f:
                        band.set_alpha(f["opacity"]/100)
                    if "ink" in f:
                        band.set_facecolor(f["ink"])
    if not f or method in (*MODEL_SCRIPTS,"joint","expr_qc","factorial","cluster","pearson","spearman","pca"):
        return ""
    ax = fig.axes[0]
    if method in ("fit","dose"):
        for band in ax.collections:
            if isinstance(band,PolyCollection):
                if "opacity" in f:
                    band.set_alpha(f["opacity"]/100)
                if "ink" in f:
                    band.set_facecolor(f["ink"])
    elif method not in GROUP_EFFECTS+("describe","intervals","rm","mixed","two_post","three") and f.get("colors") and not getattr(fig,"native_groups",False):
        group_colors(ax,f["colors"])
    names = [t.get_text() for t in ax.get_yticklabels()] if method=="intervals" else []
    for axis in fig.axes:
        intervals(axis,f,names)
    annotations(fig,f,audit)
    cropped = []
    for key,label in dimensions(method).items():
        spec = f.get("axes",{}).get(key)
        if spec and apply_axis(fig.axes[int(key.endswith("2"))],key[0],spec):
            cropped.append(label)
    return "、".join(cropped)+" 范围已缩小，请检查数据与标注是否完整" if cropped else ""
