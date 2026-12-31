"""Available views are a function of the result, not just the table type."""
from copy import deepcopy
from graph_style import views,defaults,resolve
from methods import METHODS

DISTRIBUTIONS = {"dot":"Dot + interval","bar":"Bar + interval","box":"Box + interval",
                 "violin":"Violin + interval","raincloud":"Raincloud + interval"}


def choices(plan,table,tables):
    method = plan.get("method")
    if not method:
        return DISTRIBUTIONS.copy()
    grouped = method=="pca" and table.get("layout")=="GroupedMatrix"
    output = {}
    for key,name in views(method).items():
        if key in ("model_roc","calibration") and "Validation" not in tables:
            continue
        if key=="venn" and len(plan["joint"]["sources"])>3:
            continue
        if key=="score_points" and not grouped:
            continue
        output[key] = "Scores · 95% mean ellipses" if key=="scores" and grouped else name
    return output or {"original":METHODS[method][0]}


def variant(obj,plan,key):
    style = deepcopy(resolve(obj,plan) if obj else defaults(plan))
    fine = style.setdefault("fine",{})
    fine.pop("layers",None)
    fine.pop("native",None)
    fine.pop("composition",None)
    current = style["view"] if plan else (obj or {}).get("style","dot")
    if current!=key:
        for field in ("moves","labels"):
            fine.pop(field,None)
        if plan:
            fine.pop("axes",None)
    if plan:
        style["view"] = key
    else:
        fine.setdefault("publication",{"dpi":300})
    return style
