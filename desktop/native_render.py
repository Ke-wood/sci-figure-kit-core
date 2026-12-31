"""Map original observations and frozen estimates to independently styled artists."""
from matplotlib.collections import PathCollection,PolyCollection
from matplotlib.container import ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from composition import default_group
from graph_style import COLORS


def grouped(style,draw):
    import numpy as np
    fine = style["fine"]
    palette = COLORS[style["theme"]]
    def render(ax,stats,raw,x,y,kind,desc):
        ax.figure.native_groups = True
        errors = []
        means = []
        for i,row in enumerate(stats.itertuples(index=False)):
            name = row.x
            values = raw.loc[raw[x]==name,y].tolist()
            if not values or len(values)!=row.n:
                raise ValueError("原始观测与统计结果的样本量不一致")
            color = fine.get("colors",{}).get(name,palette[0])
            active = fine.get("layers",{}).get(name,["points"]+(["bar"] if kind=="bar" else []))
            overrides = fine.get("native",{}).get("groups",{}).get(name,{})
            if name not in fine.get("layers",{}) and not any(
                    set(s)&{"scale","shift","packing"} for s in overrides.values()):
                # Preserve the original dot/bar geometry when another group changes.
                start = len(ax._children)
                if kind=="bar":
                    ax.bar(i,row.mean,width=.62,color="none",edgecolor=color,linewidth=.9)
                ax.scatter(i+np.linspace(-.18,.18,len(values)+2)[1:-1],values,
                           color=color,alpha=.42,s=10,linewidths=0)
                ax.errorbar(i,row.mean,yerr=[[row.mean-row.lower],[row.upper-row.mean]],
                            fmt="o",ms=4,capsize=3,color="#192935",linewidth=1,zorder=4)
                for a in ax._children[start:]:
                    a.sf_group,a.group_name = i,name
                errors.append(True)
                means.append(True)
                continue
            group = default_group(name)
            for role,spec in overrides.items():
                width = spec.get("scale",100)/100
                shift = spec.get("shift",0)/100
                group["layers"][role][:2] = [width,shift]
                if role=="points":
                    group["points"] = spec.get("packing","jitter")
            draw(ax,[name,values,row.mean,[row.lower,row.upper]],group,active,i,1,color,0,i)
            errors.append("no_error" not in active)
            means.append("no_center" not in active or "bar" in active)
        if getattr(ax.figure,"omitted_density",False):
            ax.figure.supxlabel("Density omitted for n < 5 or zero variance",fontsize=8)
        if not any(errors):
            return "Mean" if any(means) else ""
        return desc if all(errors) else "Error bars where shown · "+desc
    return render


def paint(artist,role,spec):
    if "z" in spec:
        artist.set_zorder(spec["z"]+(.1 if role=="box" and isinstance(artist,Line2D) else 0))
    if "alpha" in spec:
        artist.set_alpha(spec["alpha"]/100)
    if "stroke" in spec:
        width = spec["stroke"]/10
        if hasattr(artist,"set_linewidth"):
            artist.set_linewidth(width)
        if isinstance(artist,Line2D):
            artist.set_markeredgewidth(width)
    ink = spec.get("ink")
    if not ink:
        return
    if isinstance(artist,Line2D):
        artist.set_color(ink)
        artist.set_markeredgecolor(ink)
        if role=="center":
            artist.set_markerfacecolor(ink)
    elif role in ("bar","density","points"):
        if role!="points" or len(artist.get_facecolors()):
            from matplotlib.colors import to_rgba
            if role=="density" and len(artist.get_facecolors()):
                ink = to_rgba(ink,artist.get_facecolors()[0,3])
            artist.set_facecolor(ink)
        artist.set_edgecolor(spec["ink"])
    elif role=="box":
        artist.set_edgecolor(ink)
    else:
        artist.set_color(ink)


def hit_boxes(fig):
    from matplotlib.collections import LineCollection
    for ax in fig.axes:
        for a in ax.get_children():
            role = getattr(a,"sf_role",None)
            if not role or not hasattr(a,"group_name") or not a.get_visible():
                continue
            if isinstance(a,PathCollection):
                for x,y in a.get_offset_transform().transform(a.get_offsets()):
                    if ax.bbox.contains(x,y):
                        yield role,a.group_name,(x-3,y-3,x+3,y+3)
            elif isinstance(a,(PolyCollection,LineCollection)):
                for path in a.get_paths():
                    yield role,a.group_name,path.get_extents(a.get_transform()).extents
            else:
                yield role,a.group_name,a.get_window_extent().extents


def finish(fig,fine,title):
    native = fine.get("native",{})
    sig = native.get("sig",{})
    hidden = False
    for ax in fig.axes:
        for t in [*ax.lines,*ax.texts]:
            if (t.get_gid() or "").startswith("sig-"):
                if sig.get("hidden"):
                    t.set_visible(False)
                    hidden = True
                paint(t,"sig",sig)
    if hidden and fig._suptitle is not None and not title:
        if fig._suptitle.get_text().startswith("Holm "):
            fig._suptitle.set_visible(False)
    for ax in [*fig.axes,*(c for a in fig.axes for c in a.child_axes)]:
        for item in ax.containers:
            if isinstance(item,ErrorbarContainer):
                _,caps,bars = item.lines
                for part in (*caps,*bars):
                    part.sf_role = "error"
        for a in ax.get_children():
            if not hasattr(a,"sf_group") or not hasattr(a,"group_name"):
                continue
            if not hasattr(a,"sf_role"):
                a.sf_role = ("points" if isinstance(a,PathCollection) else
                             "density" if isinstance(a,PolyCollection) else
                             "bar" if isinstance(a,Rectangle) else "center")
            spec = native.get("groups",{}).get(a.group_name,{}).get(a.sf_role,{})
            paint(a,a.sf_role,spec)
