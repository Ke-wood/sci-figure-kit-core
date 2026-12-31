"""Revision-bound, current-object commands shared by chat and local clients."""
from copy import deepcopy

from graph_style import defaults,views,validate_style
from linked import STYLES,validate_links
from extensions import compose,discover,merge,require
from svg_model import edit_svg,svg_elements

RULES = """
修改当前图可用 {"op":"graph","style":{"title":"标题","theme":"muted","grid":false,"fine":{"colors":{"A":"#237866"}}}}。
style 可仅写需要改变的属性。theme 为 color、muted、mono。可选 view 用上下文列出的图型。描述图另可指定 points 布尔值。
组合 Mod 用 {"op":"graph","extensions":[{"id":"sci-figure/bars"}]}，只用当前支持的扩展。
改 SVG 用 {"op":"graph","edits":[{"layer":0,"ids":["caption"],"changes":{"text":"Trial"}}]}，仅按提供的 ID 编辑。
修改 Layout 使用 {"op":"layout","panels":[{"index":0,"x":10,"y":12}]}，位置与尺寸单位为毫米。索引从零开始。
"""


def graph_info(obj,plan,details):
    from chart_choices import DISTRIBUTIONS
    style = obj.get("appearance") or defaults(plan)
    fine = style.get("fine",{})
    result = dict(view=style["view"] if plan else obj["style"],views=list(views(plan["method"]) if plan else DISTRIBUTIONS),
                  style={k:v for k,v in style.items() if k not in ("fine","title","view")},
                  layers=[],points=obj["points"])
    if details:
        result.update(title=style["title"],colors=fine.get("colors",{}),groups=fine.get("layers",{}))
    for i,layer in enumerate(fine.get("hybrid",[])):
        item = dict(index=i,kind=layer["kind"],visible=layer.get("visible",True))
        if details:
            item["name"] = layer.get("name","")
            if layer["kind"]=="svg":
                elements = svg_elements(layer)
                item["count"] = len(elements)
                item["elements"] = [{k:x[k] for k in ("id","kind","text")} for x in elements[:60]]
        result["layers"].append(item)
    return result


def selection(doc):
    obj = doc.book.items[doc.current]
    page = doc.pages[doc.current]
    if obj["kind"]=="table":
        return [[r.topRow()+1,r.leftColumn()+1,r.bottomRow()+1,r.rightColumn()+1] for r in page.selectedRanges()]
    if obj["kind"]=="layout":
        return dict(panels=sorted(page.selected),annotation=page.notes.index)
    if obj["kind"]=="graph":
        return sorted(page.chosen)
    return []


def info(doc,details=False):
    obj = doc.book.items[doc.current]
    data = dict(selection=selection(doc) if details else [])
    if obj["kind"]=="graph":
        analysis = doc.book.items[obj["source"]]
        plan = analysis.get("plan",{})
        data["graph"] = graph_info(obj,plan,details)
        data["extensions"] = [key for key,e in discover()["entries"].items() if e["kind"]=="graph"
                              and plan.get("method","describe") in e["methods"]]
        page = doc.pages[doc.current]
        data.update(undo=page.history.can_undo,redo=page.history.can_redo)
    elif obj["kind"]=="layout":
        page = doc.pages[doc.current]
        data.update(undo=bool(page.undo_stack),redo=bool(page.redo_stack),
                    boxes=[dict(index=i,**{k:v for k,v in p.items() if k!="graph"}) for i,p in enumerate(obj["panels"])])
    return data


def graph_change(doc,cmd):
    require(set(cmd)<={"op","style","view","points","extensions","edits"} and len(cmd)>1,"未知图形操作")
    obj = deepcopy(doc.book.items[doc.current])
    require(obj["kind"]=="graph","请先选中图形")
    a = doc.book.items[obj["source"]]
    plan = a.get("plan",{})
    if plan:
        require(bool(doc.pages[a["id"]].snapshot),"需先更新分析结果")
    style = obj.setdefault("appearance",defaults(plan))
    patch = cmd.get("style",{})
    require(isinstance(patch,dict) and set(patch)<={"title","font","stroke","marker","grid","theme","fine"})
    fine = patch.get("fine",{})
    require(isinstance(fine,dict) and set(fine)<={"colors","ink","line","opacity","width","cap","publication",
            "press","axes","symbols","native","layers","composition","group_legend","moves","labels"},"不支持该精修参数")
    if "view" in cmd:
        key = cmd["view"]
        if plan:
            from chart_choices import choices
            require(key in choices(plan,doc.book.items[a["source"]],doc.pages[a["id"]].tables),"当前分析没有该视图")
            style["view"] = key
        else:
            require(key in STYLES,"不支持此分布图")
            obj["style"] = key
        for field in ("native","layers","composition","labels","moves"):
            style.get("fine",{}).pop(field,None)
    if "points" in cmd:
        require(not plan and type(cmd["points"]) is bool,"当前图不支持该点设置")
        obj["points"] = cmd["points"]
        for flags in style.get("fine",{}).get("layers",{}).values():
            if "points" in flags:
                flags.remove("points")
            if cmd["points"]:
                flags.append("points")
    merge(style,patch)
    if "edits" in cmd:
        edits = cmd["edits"]
        require(isinstance(edits,list) and 1<=len(edits)<=64)
        layers = style.get("fine",{}).get("hybrid",[])
        for edit in edits:
            require(isinstance(edit,dict) and set(edit)<={"layer","ids","action","changes"})
            index = edit["layer"]
            require(type(index) is int and 0<=index<len(layers) and layers[index]["kind"]=="svg","SVG 图层不存在")
            layers[index] = edit_svg(layers[index],edit["ids"],edit.get("action","set"),**edit.get("changes",{}))
    validate_style(style)
    if "extensions" in cmd:
        obj = compose(discover()["entries"],cmd["extensions"],obj,plan,doc.book.items[a["source"]])
    return obj


def layout_change(doc,cmd):
    require(set(cmd)=={"op","panels"} and isinstance(cmd["panels"],list) and cmd["panels"])
    obj = deepcopy(doc.book.items[doc.current])
    require(obj["kind"]=="layout","请选择 Layout")
    seen = set()
    for change in cmd["panels"]:
        require(isinstance(change,dict) and len(change)>1 and set(change)<={"index","x","y","w","h"})
        idx = change["index"]
        require(type(idx) is int and 0<=idx<len(obj["panels"]) and idx not in seen,"无效面板序号")
        seen.add(idx)
        obj["panels"][idx].update({k:v for k,v in change.items() if k!="index"})
    return obj


def candidate(doc,cmd):
    try:
        require(isinstance(cmd,dict) and cmd.get("op") in ("graph","layout"),"未知画布操作")
        item = graph_change(doc,cmd) if cmd["op"]=="graph" else layout_change(doc,cmd)
        validate_links(dict(objects=list({**doc.book.items,doc.current:item}.values()),draft=""))
        return item
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError,OverflowError) as exc:
        raise ValueError("图层或版面参数无效") from exc


def commit(doc,item):
    if item["kind"]=="graph":
        doc.graph_panel.apply_change(item,refresh=True)
    else:
        doc.pages[doc.current].change(panels=item["panels"])


def travel(doc,op):
    kind = doc.book.items[doc.current]["kind"]
    require(kind in ("graph","layout") and op in ("undo","redo") and info(doc)[op],"没有可用历史")
    if kind=="graph":
        doc.graph_panel.travel(op)
    else:
        doc.pages[doc.current].travel(op=="redo")
