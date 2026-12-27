"""Presentation only. No statistical parameters or filesystem references."""
from methods import GROUP_EFFECTS, VIEWS, THEMES

BASIC = {"dot":"Dot plot","bar":"Bar plot"}
COLORS = {
    "color": ("#0072B2","#D55E00","#008365","#995486","#866800","#48556C"),
    "muted": ("#365D78","#B05542","#31746A","#866888","#89652F","#626672"),
    "mono": ("#31363A",)*6,
}


def views(method):
    if method in GROUP_EFFECTS:
        return VIEWS
    if method in ("oneway","welch_anova","paired","welch"):
        return BASIC
    return {}


def defaults(plan):
    method = plan.get("method")
    return dict(view=plan.get("view",next(iter(views(method)),"original")),
                theme=plan.get("theme","color"),title="",font=100,stroke=100,marker=100,
                grid=method not in ("pair_py","pair_r","kruskal","wilcoxon","friedman","factorial"))


def validate_style(style):
    if (not isinstance(style,dict) or set(style)!=set(defaults({}))
            or style["view"] not in (*VIEWS,*BASIC,"original") or style["theme"] not in tuple(THEMES)
            or type(style["grid"]) is not bool or not isinstance(style["title"],str)
            or len(style["title"])>64 or not style["title"].isprintable()
            or any(type(style[k]) is not int or not 60<=style[k]<=160 for k in ("font","stroke","marker"))):
        raise ValueError("图形属性无效")


def resolve(obj,plan):
    style = obj.get("appearance") or defaults(plan)
    if style["view"] not in views(plan.get("method")):
        style = dict(style,view=defaults(plan)["view"])
    return style
