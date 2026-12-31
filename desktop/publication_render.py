"""Apply physical print settings before measuring labels and freezing layout."""
import math

from matplotlib import font_manager
from matplotlib.text import Text
from matplotlib.collections import LineCollection
from matplotlib.container import ErrorbarContainer
from publication_spec import MAX_PIXELS


def configure(fig,spec):
    if not spec:
        return
    if "width_mm" in spec:
        fig.set_size_inches(spec["width_mm"]/25.4,spec["height_mm"]/25.4)
    dpi = spec.get("dpi",300)
    w,h = fig.get_size_inches()
    if math.floor(w*dpi)*math.floor(h*dpi)>MAX_PIXELS:
        raise ValueError("输出超过 4000 万像素，请降低 dpi 或缩小版面")
    strokes(fig,spec)


def typography(fig,spec):
    if not spec:
        return
    family = spec.get("family")
    if family:
        try:
            font_manager.findfont(family,fallback_to_default=False)
        except ValueError:
            raise ValueError("未安装字体 "+family+"，请更换字体") from None
    for text in fig.findobj(Text):
        if family:
            text.set_fontfamily(list(dict.fromkeys([family,"Microsoft YaHei","DejaVu Sans"])))
        if "font_pt" in spec:
            text.set_fontsize(spec["font_pt"]+(2 if text is fig._suptitle else 0))


def strokes(fig,spec):
    if "stroke_pt" in spec:
        pt = spec["stroke_pt"]
        for ax in fig.axes:
            for spine in ax.spines.values():
                spine.set_linewidth(pt)
            ax.tick_params(which="both",width=pt)
            for obj in [*ax.lines,*ax.patches]:
                if obj.get_linewidth()>0:
                    obj.set_linewidth(pt)
            for col in ax.collections:
                if isinstance(col,LineCollection):
                    col.set_linewidth(pt)
            for item in ax.containers:
                if isinstance(item,ErrorbarContainer):
                    for cap in item.lines[1]:
                        cap.set_markeredgewidth(pt)


def check_layout(fig,spec):
    if not spec:
        return ""
    renderer = fig.canvas.get_renderer()
    w,h = fig.canvas.get_width_height()
    # Locators can allocate tick text outside the visible interval.
    invisible = set()
    for ax in fig.axes:
        for axis in (ax.xaxis,ax.yaxis):
            lo,hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                if not lo<=tick.get_loc()<=hi:
                    invisible.update((tick.label1,tick.label2))
    for t in fig.findobj(Text):
        if t in invisible:
            continue
        if not t.get_visible() or not t.get_text():
            continue
        x,y,r,b = t.get_window_extent(renderer).extents
        if x < -2 or y < -2 or r>w+2 or b>h+2:
            return "文字可能超出版面，请检查尺寸、字号和标注位置"
    for ax in fig.axes:
        for labels in (ax.get_xticklabels(),ax.get_yticklabels()):
            boxes = [t.get_window_extent(renderer) for t in labels if t.get_text() and t not in invisible]
            if any(a.overlaps(b) for a,b in zip(boxes,boxes[1:])):
                return "刻度文字可能重叠，请增大版面或调整刻度"
    return ""


def descriptive(data,style,distribution=None):
    import matplotlib.pyplot as plt
    from graph_style import COLORS
    fig,ax = plt.subplots(figsize=(6,4),layout="constrained")
    ax.spines[["top","right"]].set_visible(False)
    fine = style.get("fine",{})
    palette = COLORS[style["theme"]]
    labels = []
    handles = []
    omitted = False
    errors = []
    centers = []
    for i,(name,values,m,e) in enumerate(data["groups"]):
        start = len(ax._children)
        color = fine.get("colors",{}).get(name,palette[i%len(palette)])
        low,high = e if isinstance(e,list) else (m-e,m+e)
        layers = fine.get("layers",{}).get(name)
        density = "density" in layers if layers is not None else data["chart"] in ("violin","raincloud")
        if density and (len(values)<5 or min(values)==max(values)) and layers is not None and set(layers)-{"half"}=={"density","no_center","no_error"}:
            raise ValueError(name+" 的密度需要至少五个有变异观测")
        omitted |= density and (len(values)<5 or min(values)==max(values))
        if ("bar" in layers if layers is not None else data["chart"]=="bar"):
            ax.bar(i,m,width=.62,color=color,alpha=.32)
        center = i
        previous = len(ax.collections)
        placement = fine.get("native",{}).get("groups",{}).get(name,{})
        options = {"placement":placement} if "wing" in placement.get("density",{}) else {}
        if layers is not None:
            center = distribution(ax,i,values,color,data["chart"],layers=layers,**options)
        elif data["chart"] in ("box","violin","raincloud"):
            center = distribution(ax,i,values,color,data["chart"],points=data["points"],**options)
        elif data["points"]:
            x = [i+(-1 if k%2 else 1)*(1+k//2)*min(.08,.25/math.ceil(len(values)/2))
                 for k in range(len(values))]
            ax.scatter(x,values,s=18,facecolors="none",edgecolors=color,linewidths=.9,zorder=2)
        for artist in list(ax.collections)[previous:]:
            artist.group_name = name
        errors.append("no_error" not in (layers or []))
        centers.append("no_center" not in (layers or []))
        first_marker = len(ax._children)
        if errors[-1]:
            ax.errorbar(center,m,yerr=[[m-low],[high-m]],fmt="o" if centers[-1] else "none",
                        ms=5,color="#223548",mfc=color,capsize=4,lw=1,zorder=3)
        elif centers[-1]:
            ax.plot(center,m,"o",ms=5,color="#223548",mfc=color,zorder=3)
        for artist in ax._children[first_marker:]:
            artist.sf_anchor = center
        for artist in ax._children[start:]:
            artist.sf_group = i
            artist.group_name = name
        if fine.get("group_legend"):
            from matplotlib.lines import Line2D
            handles.append(Line2D([],[],marker="o",ls="",color=color,label=name))
        labels.append(f"{name}\n(n = {len(values)})")
    if fine.get("native",{}).get("extra"):
        from native_render import duplicate,repeated_error
        duplicate(ax,style,data["groups"],palette)
        errors = [flag or repeated_error(fine["native"]["extra"],g[0]) for flag,g in zip(errors,data["groups"])]
    if handles:
        ax.legend(handles=handles,frameon=False)
    if omitted:
        fig.supxlabel("Density omitted for n < 5 or zero variance",fontsize=8)
    ax.set_xticks(range(len(labels)),labels)
    ax.set_xlim(-.5,len(labels)-.5)
    ax.set_ylabel("Response (a.u.)")
    desc = {"IQR":"Median [Q1, Q3]","95% CI":"Mean and 95% t CI",
            "Bootstrap":"Mean and 95% bootstrap CI (2,000)"}
    title = desc.get(data["error"],"Mean ± "+data["error"])
    if not any(errors):
        title = ("Median" if data["error"]=="IQR" else "Mean") if any(centers) else ""
    elif not all(errors):
        title = "Error bars where shown · "+title
    ax.set_title(title,loc="left")
    return fig
