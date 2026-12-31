"""Independent page-local numeric axis groups, keyed by graph ID."""
from graph_axes import validate_axis,axis_values
from publication_spec import validate_publication


def validate(item):
    cfg = item["uniform"]
    ids = {p["graph"] for p in item["panels"]}
    if "legend_sources" in cfg:
        scope = cfg["legend_sources"]
        if (not cfg.get("legend") or not isinstance(scope,list) or not scope or
                not all(isinstance(k,str) and k in ids for k in scope) or len(set(scope))!=len(scope)):
            raise ValueError("共享图例成员无效")
    groups = cfg.get("axis_groups",[])
    if not isinstance(groups,list):
        raise ValueError("坐标轴组无效")
    used = set()
    for g in groups:
        if (not isinstance(g,dict) or set(g)!={"axis","graphs","spec","title"} or g["axis"] not in ("x","y")
                or not isinstance(g["graphs"],list) or not g["graphs"] or not isinstance(g["title"],str)
                or len(g["title"])>100 or not g["title"].isprintable()):
            raise ValueError("坐标轴组格式错误")
        validate_axis(g["spec"])
        for k in g["graphs"]:
            if not isinstance(k,str) or k not in ids or (k,g["axis"]) in used or (g["axis"]=="y" and cfg.get("share_y")):
                raise ValueError("分图缺失或坐标轴重复联动")
            used.add((k,g["axis"]))
    styles = cfg.get("panel_styles",{})
    if not isinstance(styles,dict) or not set(styles)<=ids:
        raise ValueError("选区样式缺少来源")
    for s in styles.values():
        if not isinstance(s,dict) or set(s)-{"family","font_pt","stroke_pt","theme"} or s.get("theme","color") not in ("color","muted","mono"):
            raise ValueError("分图样式无效")
        validate_publication({k:v for k,v in s.items() if k!="theme"})


def prune(cfg,ids,axis=None):
    out = dict(cfg)
    if not axis and "legend_sources" in cfg:
        keep = [k for k in cfg["legend_sources"] if k in ids]
        if keep:
            out["legend_sources"] = keep
        else:
            for key in ("legend_sources","legend","lock"):
                out.pop(key,None)
    if "axis_groups" in cfg:
        groups = []
        for g in cfg["axis_groups"]:
            keep = [k for k in g["graphs"] if k in ids or axis and axis!=g["axis"]]
            if keep:
                groups.append(dict(g,graphs=keep))
        out["axis_groups"] = groups
    if not axis and "panel_styles" in cfg:
        out["panel_styles"] = {k:v for k,v in cfg["panel_styles"].items() if k in ids}
    return out


def assign(item,ids,axis,spec,title=""):
    all_ids = list(dict.fromkeys(p["graph"] for p in item["panels"]))
    cfg = dict(item["uniform"])
    if axis=="y" and cfg.pop("share_y",False):
        cfg["axis_groups"] = cfg.get("axis_groups",[])+[dict(axis="y",graphs=all_ids,spec={},title="")]
    out = prune(cfg,set(all_ids)-set(ids),axis)
    if spec is not None:
        validate_axis(spec)
        out.setdefault("axis_groups",[]).append(dict(axis=axis,graphs=list(dict.fromkeys(ids)),spec=spec,title=title))
    validate(dict(item,uniform=out))
    return out


def resolve(item,jobs,render):
    from matplotlib.ticker import MaxNLocator
    panels = item["panels"]
    cache = {}
    for g in item["uniform"].get("axis_groups",[]):
        axis = g["axis"]
        indexes = [i for i,p in enumerate(panels) if p["graph"] in g["graphs"]]
        for i in indexes:
            if i not in cache:
                probe = dict(jobs[i])
                probe.pop("linked",None)
                cache[i] = render(**probe,probe="xy")
        if any(axis not in cache[i] for i in indexes):
            raise ValueError("请选择同量纲的连续数值轴，分类轴或非线性轴不能联动")
        limits = [cache[i][axis] for i in indexes]
        lo,hi,ticks = axis_values(g["spec"],min(r[0] for r in limits),max(r[1] for r in limits))
        if ticks is None:
            ticks = [float(t) for t in MaxNLocator(nbins=5).tick_values(lo,hi) if lo<=t<=hi]
        for i in indexes:
            jobs[i].setdefault("linked",{})[axis] = (lo,hi,ticks,g["title"])


def numeric(ax):
    from matplotlib.ticker import ScalarFormatter
    return {k:tuple(map(float,getattr(ax,"get_"+k+"lim")())) for k,a in (("x",ax.xaxis),("y",ax.yaxis))
            if isinstance(a.get_major_formatter(),ScalarFormatter) and a.get_scale()=="linear"
            and not a.get_inverted()}


def apply(ax,linked):
    from matplotlib.ticker import FixedLocator
    notes = []
    for k,(lo,hi,ticks,title) in linked.items():
        axis = getattr(ax,k+"axis")
        a,b = getattr(ax,"get_"+k+"lim")()
        if lo>a or hi<b:
            notes.append(k.upper()+" 轴手动范围小于自动范围，请检查裁切")
        getattr(ax,"set_"+k+"lim")(lo,hi)
        axis.set_major_locator(FixedLocator(ticks))
        if title:
            axis.set_label_text(title)
    return " · ".join(notes)
