"""Page-only overrides. Source graphs and analysis snapshots remain untouched."""
import json
from pathlib import Path

from press import INDEPENDENT,PROFILES
from graph_style import COLORS

STYLE_KEYS = {"family","font_pt","stroke_pt"}
EXTRAS = {"profile","lock","legend","share_y","axis_groups","panel_styles","legend_sources"}


def validate(uniform):
    if uniform.get("profile","") not in ("","nature","science","cell"):
        raise ValueError("未知版面主题")
    for key in ("lock","legend","share_y"):
        if key in uniform and type(uniform[key])!=bool:
            raise ValueError("无效的统一样式选项")
    if uniform.get("legend") and not uniform.get("lock"):
        raise ValueError("共享图例需锁定组色")
    if uniform.get("lock") and uniform.get("theme")=="mono":
        raise ValueError("灰阶不适用于按颜色识别组别，请选择彩色或柔和色板")


def panel_height(item,p):
    space = 12 if item.get("uniform",{}).get("legend") else 0
    return min(p["h"],item["height"]-space-p["y"]) if space else p["h"]


def group_names(folder):
    if (folder/"description.json").exists():
        desc = json.loads((folder/"description.json").read_text("utf8"))
        return [r[0] for r in desc["groups"]]
    request = json.loads((folder/"request.json").read_text("utf8"))
    if request["plan"]["method"] in INDEPENDENT:
        return list(dict.fromkeys(str(row[0]) for row in request["rows"]))
    return []


def prepare_page(folder,item):
    cfg = item["uniform"]
    profile = PROFILES.get(cfg.get("profile"),{})
    if cfg.get("profile") and not profile:
        raise ValueError("缺少出版主题，请同步 sci-figure Mod")
    roots = [Path(folder)/str(i) for i in range(len(item["panels"]))]
    names = [group_names(root) for root in roots]
    if cfg.get("share_y") and not all(names):
        raise ValueError("共享 Y 轴仅适用于同量纲描述图和独立组均值图")
    if "legend_sources" in cfg:
        members = set(cfg["legend_sources"])
        names = [group if p["graph"] in members else [] for p,group in zip(item["panels"],names)]
        if any(not group and p["graph"] in members for p,group in zip(item["panels"],names)):
            raise ValueError("选中图例成员不支持按组名着色，请核对来源图")
    colors = {}
    if cfg.get("lock"):
        palette = profile.get("palette",COLORS[cfg.get("theme","color")])
        order = sorted({name for groups in names for name in groups})
        if not order or len(order)>len(palette):
            raise ValueError(f"请使用 1–{len(palette)} 个独立组名称，或关闭组色锁定")
        colors = dict(zip(order,palette))
    styles = []
    for root,groups in zip(roots,names):
        style = json.loads((root/"appearance.json").read_text("utf8"))
        fine = style.setdefault("fine",{})
        if profile:
            fine["press"] = dict(profile=cfg["profile"],smart=True,legend="auto")
            style["grid"] = profile["grid"]
            style["theme"] = "color"
        if "theme" in cfg:
            style["theme"] = cfg["theme"]
        if colors and groups and any(g["series"] for g in fine.get("composition",{}).get("groups",{}).values()):
            raise ValueError("多系列已按系列着色，请关闭整页按来源组锁色与图例")
        if cfg.get("legend") and (groups or "legend_sources" not in cfg):
            fine.pop("group_legend",None)
        if colors and groups:
            fine["colors"] = {name:colors[name] for name in groups}
            for extra in fine.get("native",{}).get("extra",[]):
                extra["style"].pop("ink",None)
            for roles in fine.get("native",{}).get("groups",{}).values():
                for layer in roles.values():
                    layer.pop("ink",None)
            # A per-point override must not contradict the page legend.
            for spec in fine.get("symbols",{}).values():
                if spec.get("fill")!="none":
                    spec.pop("fill",None)
                spec.pop("edge",None)
            if "symbols" in fine:
                fine["symbols"] = {k:v for k,v in fine["symbols"].items() if v}
                if not fine["symbols"]:
                    del fine["symbols"]
        if cfg.get("share_y") and "axes" in fine:
            fine["axes"].pop("y",None)
        uid = item["panels"][len(styles)].get("graph")
        for g in cfg.get("axis_groups",[]):
            if uid in g["graphs"]:
                fine.get("axes",{}).pop(g["axis"],None)
        styles.append(style)
    return styles,colors
