"""Map original observations and frozen estimates to independently styled artists."""
from matplotlib.collections import PathCollection,PolyCollection
from matplotlib.container import ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from composition import default_group
from graph_style import COLORS


def duplicate(ax,style,groups,palette):
    extra = style.get("fine",{}).get("native",{}).get("extra",[])
    if not extra:
        return
    from graph_worker import template
    for i,g in enumerate(groups):
        color = style["fine"].get("colors",{}).get(g[0],palette[i%len(palette)])
        template("series_plot.py")["copies"](ax,g,extra,i,1,color,0,i)


def grouped(style,draw):
    import numpy as np
    fine = style["fine"]
    palette = COLORS[style["theme"]]
    def render(ax,stats,raw,x,y,kind,desc):
        ax.figure.native_groups = True
        targets = []
        errors = []
        means = []
        for i,row in enumerate(stats.itertuples(index=False)):
            name = row.x
            values = raw.loc[raw[x]==name,y].tolist()
            if not values or len(values)!=row.n:
                raise ValueError("原始观测与统计结果的样本量不一致")
            targets.append([name,values,row.mean,[row.lower,row.upper]])
            color = fine.get("colors",{}).get(name,palette[0])
            active = fine.get("layers",{}).get(name,["points"]+(["bar"] if kind=="bar" else []))
            overrides = fine.get("native",{}).get("groups",{}).get(name,{})
            if name not in fine.get("layers",{}) and not any("packing" in s for s in overrides.values()):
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
                if role=="density" and "wing" in spec:
                    group["wing"] = spec["wing"]
                if role=="points":
                    group["points"] = spec.get("packing","jitter")
            draw(ax,[name,values,row.mean,[row.lower,row.upper]],group,active,i,1,color,0,i)
            errors.append("no_error" not in active)
            means.append("no_center" not in active or "bar" in active)
        duplicate(ax,style,targets,palette[:1])
        extra = fine.get("native",{}).get("extra",[])
        for idx,g in enumerate(targets):
            errors[idx] |= repeated_error(extra,g[0])
        if getattr(ax.figure,"omitted_density",False):
            ax.figure.supxlabel("Density omitted for n < 5 or zero variance",fontsize=8)
        if not any(errors):
            return "Mean" if any(means) else ""
        return desc if all(errors) else "Error bars where shown · "+desc
    return render


def repeated_error(extra,name):
    return any(t["group"]==name and t["role"]=="error" and not t.get("hidden") for t in extra)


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
            if hasattr(a,"sf_copy"):
                role = "copy"+str(a.sf_copy)
            if isinstance(a,PathCollection):
                for x,y in a.get_offset_transform().transform(a.get_offsets()):
                    if ax.bbox.contains(x,y):
                        yield role,a.group_name,(x-3,y-3,x+3,y+3)
            elif isinstance(a,(PolyCollection,LineCollection)):
                for path in a.get_paths():
                    yield role,a.group_name,path.get_extents(a.get_transform()).extents
            else:
                yield role,a.group_name,a.get_window_extent().extents


def bind_pairs(fig,method):
    import hashlib,json
    pairs = {}
    for gid,names in getattr(fig,"sf_pairs",{}).items():
        raw = json.dumps([method,*sorted(names)],ensure_ascii=False).encode()
        key = gid.rsplit("-",1)[0]+"-"+hashlib.sha256(raw).hexdigest()[:32]
        pairs[gid] = (key," ↔ ".join(names))
    fig.sf_bindings = pairs
    return pairs


def finish(fig,fine,title):
    native = fine.get("native",{})
    sig = native.get("sig",{})
    pending = []
    hidden = shown = False
    for ax in fig.axes:
        for t in [*ax.lines,*ax.texts]:
            if (t.get_gid() or "").startswith("sig-"):
                gid = t.get_gid().replace("bracket","label")
                key = getattr(fig,"sf_bindings",{}).get(gid,(gid,))[0]
                specific = native.get("comparisons",{}).get(key,{})
                if sig.get("hidden") or specific.get("hidden"):
                    t.set_visible(False)
                    hidden = True
                else:
                    shown = True
                paint(t,"sig",{**sig,**specific})
    if hidden and fig._suptitle is not None and not title:
        if fig._suptitle.get_text().startswith("Holm "):
            if shown:
                fig._suptitle.set_text("Selected Holm P < 0.05")
            else:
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
            if hasattr(a,"sf_copy"):
                spec = native["extra"][a.sf_copy]["style"]
            if not hasattr(a,"sf_slot"):
                from native_geometry import place
                place(a,spec)
            paint(a,a.sf_role,spec)
            if (isinstance(a,PathCollection) and (hasattr(a,"sf_slot") or spec.get("aligned"))
                    and spec.get("packing") in ("left","right")):
                pending.append((a,spec))
    if pending:
        from native_geometry import pack_side
        # Titles and tick labels change the true data area under constrained layout.
        fig.draw_without_rendering()
        for artist,spec in pending:
            pack_side(artist,spec)
