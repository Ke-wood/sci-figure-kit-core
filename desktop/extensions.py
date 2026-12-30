"""Declarative Mod contributions. No imports or commands from manifests or projects."""
from copy import deepcopy
import hashlib
import json
import math
import re
from pathlib import Path

from composition import split,default_group,LAYERS
from graph_style import validate_style,defaults,views
from methods import METHODS,DOWNSTREAM,validate_plan
from mod_inventory import vendor_file
from press import folder
from sheet_formats import descriptive
from linked import ERRORS,STYLES,summarize

VERSION = "sci-figure/extensions/1"
PRESETS = {"dot":[],"bar":["bar"],"box":["box"],"violin":["density"],"raincloud":["box","density","half"]}
FLAGS = {"points","bar","box","density","half","no_center","no_error"}


def require(ok,msg="无效扩展定义"):
    if not ok:
        raise ValueError(msg)


def ident(s):
    return isinstance(s,str) and re.fullmatch("[a-z][a-z0-9_-]{0,47}",s)


def label(s):
    return isinstance(s,str) and 0<len(s)<=96 and s.isprintable()


def number(x):
    return type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e6


def params(entry,values):
    fields = entry.get("fields",{})
    require(isinstance(fields,dict) and len(fields)<=16 and isinstance(values,dict)
            and values.keys()<=fields.keys(),"未知扩展参数")
    result = {}
    for name,f in fields.items():
        require(ident(name) and isinstance(f,dict) and label(f["label"]))
        v = values.get(name,f["default"])
        t = f["type"]
        if t=="choice":
            opts = f["choices"]
            require(isinstance(opts,list) and 1<=len(opts)<=48 and all(map(label,opts))
                    and isinstance(v,str) and v in opts,name)
        elif t=="number":
            require(all(map(number,[f["min"],f["max"],v])) and f["min"]<=v<=f["max"],name)
        else:
            require(t=="bool" and type(v) is bool,name)
        result[name] = v
    return result


def fill(value,p):
    if isinstance(value,dict):
        if set(value)=={"param"}:
            return p[value["param"]]
        return {k:fill(v,p) for k,v in value.items()}
    if isinstance(value,list):
        return [fill(v,p) for v in value]
    return value


def validate_entry(e):
    require(ident(e["id"]) and label(e["label"]))
    base = {"id","label","fields","kind"}
    p = params(e,{})
    if e["kind"]=="analysis":
        require(set(e)<=base|{"method","options"} and e["method"] in METHODS
                and e["method"] not in DOWNSTREAM)
        require(isinstance(e.get("options",{}),dict) and not {"method","unit","design"}&e.get("options",{}).keys())
        fill(e.get("options",{}),p)
    else:
        require(e["kind"]=="graph" and set(e)<=base|{"methods","patch"})
        require(isinstance(e["methods"],list) and e["methods"] and set(e["methods"])<=METHODS.keys())
        patch = fill(e["patch"],p)
        require(isinstance(patch,dict) and patch and set(patch)<={"view","add","remove","split","widths",
                "palette","fine","style","overlay","svg_text"})
        if set(patch)&{"add","remove","split","widths","palette"}:
            require(e["methods"]==["describe"],"独立分组图层只适用于描述图")


def discover(root=None,state=None):
    root = Path(root or folder)
    entries,issues = {},{}
    if state is None:
        try:
            path = vendor_file()
            state = json.loads(path.read_text("utf8"))["mods"] if path.exists() else {}
            require(isinstance(state,dict))
        except (OSError,KeyError,TypeError,ValueError) as exc:
            return dict(entries={},issues={"state":str(exc)})
    for path in sorted(root.glob("*/extensions.json")):
        mid = path.parent.name
        try:
            require(ident(mid) and not path.is_symlink() and not path.parent.is_symlink())
            info = state.get(mid,{})
            if str(info.get("enabled",True)).strip().lower() in ("false","0","off","no"):
                continue
            require(path.stat().st_size<=131072)
            require(json.loads((path.parent/"mod.json").read_text("utf-8-sig"))["id"]==mid)
            raw = path.read_bytes()
            spec = json.loads(raw.decode("utf-8-sig"))
            require(spec["schema"]==VERSION and label(spec["version"]) and set(spec)=={"schema","version","entries"})
            require(isinstance(spec["entries"],list) and 1<=len(spec["entries"])<=64)
            batch = {}
            for e in spec["entries"]:
                validate_entry(e)
                key = mid+"/"+e["id"]
                require(key not in batch,"重复扩展 ID")
                batch[key] = dict(e,version=spec["version"],sha256=hashlib.sha256(raw).hexdigest())
            entries.update(batch)
        except (ValueError,KeyError,TypeError,AttributeError,OSError,RecursionError,OverflowError) as exc:
            issues[mid] = str(exc)
    return dict(entries=entries,issues=issues)


def resolve_step(entries,step,kind):
    require(isinstance(step,dict) and set(step)<={"id","params","groups","version","sha256"})
    key = step.get("id")
    require(isinstance(key,str) and key in entries,"未安装或已禁用的 Mod 扩展")
    e = entries[key]
    require(e["kind"]==kind and all(step.get(k,e[k])==e[k] for k in ("version","sha256")),"类型或版本不匹配")
    p = params(e,step.get("params",{}))
    stamp = dict(id=key,version=e["version"],sha256=e["sha256"],params=p)
    return e,p,stamp


def analyze_plan(entries,step,unit):
    from operations import interval
    e,p,stamp = resolve_step(entries,step,"analysis")
    require("groups" not in step and isinstance(unit,str) and unit.strip() and len(unit)<=100 and unit.isprintable())
    method = e["method"]
    options = fill(e.get("options",{}),p)
    plan = dict(interval=interval(method),annotation="none",method=method,unit=unit)
    plan.update(options)
    if method=="describe":
        require(set(options)<={"interval"} and plan["interval"] in ERRORS)
    else:
        validate_plan(plan)
    stamp["unit"] = unit
    return plan,stamp


def merge(obj,patch):
    for k,v in patch.items():
        if isinstance(v,dict) and isinstance(obj.get(k),dict):
            merge(obj[k],v)
        else:
            obj[k] = deepcopy(v)


def compose(entries,steps,graph,plan,table):
    """Resolve to editable native properties. Never change the table or the analysis."""
    require(isinstance(steps,list) and 1<=len(steps)<=32,"请选择 1 至 32 个扩展")
    obj = deepcopy(graph)
    method = plan.get("method","describe")
    style = obj.setdefault("appearance",defaults(plan))
    fine = style.setdefault("fine",{})
    stamps = []
    for step in steps:
        e,p,stamp = resolve_step(entries,step,"graph")
        require(method in e["methods"],"当前结果不兼容 "+e["label"])
        patch = fill(e["patch"],p)
        if "view" in patch:
            view = patch["view"]
            if method=="describe":
                require(view in STYLES)
                obj["style"] = view
            else:
                require(view in views(method))
                style["view"] = view
        require(isinstance(patch.get("style",{}),dict) and isinstance(patch.get("fine",{}),dict))
        require(set(patch.get("style",{}))<={"theme","title","font","stroke","marker","grid"})
        merge(style,patch.get("style",{}))
        require("spread" not in patch.get("fine",{}),"样式不能改变统计区间")
        merge(fine,patch.get("fine",{}))
        if "overlay" in patch:
            fine.setdefault("hybrid",[]).extend(patch["overlay"])
        if "svg_text" in patch:
            from svg_model import edit_svg,svg_elements
            changes = patch["svg_text"]
            require(isinstance(changes,dict) and changes and set(changes)<={"fill","font-family","font-weight","font-size"})
            matched = 0
            stack = fine.get("hybrid",[])
            for i,layer in enumerate(stack):
                if layer["kind"]=="svg" and layer.get("visible",True):
                    ids = [o["id"] for o in svg_elements(layer) if o["kind"]=="text"]
                    if ids:
                        stack[i] = edit_svg(layer,ids,**changes)
                        matched += len(ids)
            require(matched,"需要含可编辑文字的可见 SVG 图层")
        if set(patch)&{"add","remove","split","widths","palette"}:
            names = [g[0] for g in summarize(descriptive(table),"SD")]
            targets = step.get("groups",names)
            require(isinstance(targets,list) and targets and set(targets)<=set(names)
                    and len(targets)==len(set(targets)),"目标组不存在或重复")
            if "groups" in step:
                stamp["groups"] = targets
            for i,name in enumerate(names):
                if name not in targets:
                    continue
                if "palette" in patch:
                    colors = patch["palette"]
                    require(isinstance(colors,list) and colors)
                    fine.setdefault("colors",{})[name] = colors[i%len(colors)]
                if "add" in patch or "remove" in patch:
                    layers = fine.setdefault("layers",{})
                    active = layers.setdefault(name,PRESETS[obj["style"]]+(["points"] if obj["points"] else []))
                    for k in ("remove","add"):
                        flags = patch.get(k,[])
                        require(isinstance(flags,list) and set(flags)<=FLAGS)
                        for flag in flags:
                            if k=="remove" and flag in active:
                                active.remove(flag)
                            if k=="add" and flag not in active:
                                active.append(flag)
                    require(set(active)-{"no_center","no_error"} or not {"no_center","no_error"}<=set(active),
                            "不能隐藏所有数据图层")
                if "split" in patch or "widths" in patch:
                    groups = fine.setdefault("composition",{}).setdefault("groups",{})
                    group = groups.setdefault(name,default_group(name))
                    if "split" in patch:
                        require(patch["split"] in ("left","right"))
                        sign = 1 if patch["split"]=="right" else -1
                        split(group,sign==1)
                        active = fine.get("layers",{}).get(name,PRESETS[obj["style"]])
                        if "bar" in active:
                            specs = group["layers"]
                            width,offset,_ = specs["bar"]
                            # Leave space for hollow observations without moving the data vertically.
                            if not offset:
                                specs["bar"][1] = -.09*sign
                            edge = sign*specs["bar"][1]+.34*width
                            lane = min(.44,max(.23,edge+.055))
                            specs["points"][:2] = [max(.06,(.47-lane)/.31),sign*lane]
                            if "box" not in active:
                                for k in ("center","error"):
                                    specs[k][1] = specs["bar"][1]
                    for layer,width in patch.get("widths",{}).items():
                        require(layer in LAYERS)
                        group["layers"][layer][0] = width
        else:
            require("groups" not in step,"该扩展作用于整图")
        validate_style(style)
        stamps.append(stamp)
    obj.setdefault("extensions",[]).extend(stamps)
    validate_trace(obj["extensions"])
    return obj


def validate_trace(trace):
    require(isinstance(trace,list) and 1<=len(trace)<=128 and len(json.dumps(trace))<=65536)
    for item in trace:
        require(isinstance(item,dict) and set(item)<={"id","version","sha256","params","unit","groups"})
        require({"id","version","sha256","params"}<=item.keys() and isinstance(item["sha256"],str))
        require(isinstance(item["id"],str) and re.fullmatch("[a-z][a-z0-9_-]{0,47}/[a-z][a-z0-9_-]{0,47}",item["id"])
                and label(item["version"]) and re.fullmatch("[0-9a-f]{64}",item["sha256"]))
        require(isinstance(item["params"],dict) and all(ident(k) and (label(v) or number(v) or type(v) is bool)
                for k,v in item["params"].items()))
        require(isinstance(item.get("groups",[]),list) and all(isinstance(g,str) for g in item.get("groups",[])))
        require(isinstance(item.get("unit",""),str) and len(item.get("unit",""))<=100)
