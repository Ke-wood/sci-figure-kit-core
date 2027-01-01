"""Resolve editable personal and enabled Mod candidates without touching the book."""
from copy import deepcopy
import json
from extensions import discover,compose
from graph_style import defaults,resolve
from native_bundles import guard_positions
from shape_library import Shapes,apply_mapping
from shape_catalog import ShapeCatalog


def candidates(directory,obj,plan,table,root,groups,error):
    method = plan.get("method","describe")
    base = deepcopy(obj or dict(style="dot",points=True))
    base["appearance"] = deepcopy(resolve(obj,plan) if obj else defaults(plan))
    fine = base["appearance"].setdefault("fine",{})
    if not plan:
        fine.setdefault("publication",{"dpi":300})

    def card(graph):
        item = dict(style=graph["appearance"])
        if "extensions" in graph:
            item["extensions"] = graph["extensions"]
        if not plan:
            item["data"] = dict(groups=groups,error=error,chart=graph["style"],points=graph["points"])
        return item

    if method in ("describe","games","tukey","welch","oneway","welch_anova"):
        if plan:
            request = json.loads((root/"request.json").read_text("utf8"))
            names = list(dict.fromkeys(str(r[0]) for r in request["rows"]))
        else:
            names = [g[0] for g in groups]
        try:
            recipes = Shapes(directory).list_all()
            meta = ShapeCatalog(directory).list_all()
        except (OSError,ValueError) as exc:
            yield None,"个人图型库读取失败 · "+str(exc),None
            recipes = {}
        for name,recipe in recipes.items():
            n = len(recipe["layers"])
            record = meta.get(name,{})
            label = ("★ " if record.get("favorite") else "")+"个人 · "+name
            if record.get("category"):
                label += " / "+record["category"]
            selection = {t:str(i%n) for i,t in enumerate(names) if n==1 or i<n}
            graph = deepcopy(base)
            try:
                graph["appearance"]["fine"] = apply_mapping(fine,selection,recipe)
            except ValueError as exc:
                yield None,label+" · "+str(exc),None
                continue
            item = card(graph)
            if n not in (1,len(names)):
                label += " · 部分映射"
                item["mapping"] = [f"{t} ← {int(s)+1}" for t,s in selection.items()]
            yield "personal/"+name,label,item

    info = discover()
    for mid,issue in info["issues"].items():
        yield None,str(mid)+" · "+str(issue),None
    entries = info["entries"]
    for key,e in entries.items():
        if e["kind"]!="graph" or method not in e["methods"]:
            continue
        try:
            graph = compose(entries,[dict(id=key)],base,plan,table)
            guard_positions(fine,graph["appearance"].get("fine",{}))
        except (KeyError,TypeError,IndexError,AttributeError,ValueError,OverflowError) as exc:
            yield None,key+" · "+str(exc),None
            continue
        yield "mod/"+key,"Mod · "+e["label"],card(graph)
