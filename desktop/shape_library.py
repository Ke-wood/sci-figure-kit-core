"""Portable category-layer recipes. Local slots replace source group labels."""
from copy import deepcopy
from uuid import uuid4
from graph_style import validate_fine
from group_layers import layers
from composition import default_group
from style_library import StyleLibrary


def check(recipe):
    def require(ok):
        if not ok:
            raise ValueError("组合模板结构无效")
    require(isinstance(recipe,dict) and set(recipe)=={"layers","native","symbols"})
    flags,native,symbols = (recipe[k] for k in ("layers","native","symbols"))
    require(isinstance(flags,dict) and 1<=len(flags)<=128 and set(flags)=={str(i) for i in range(len(flags))})
    require(isinstance(native,dict) and set(native)<={"groups","extra","bundles"})
    require(isinstance(symbols,dict) and set(symbols)<=set(flags))
    validate_fine(recipe)
    require(set(native.get("groups",{}))<=set(flags))
    require(all(item["group"] in flags for item in native.get("extra",[])))
    for b in native.get("bundles",[]):
        require(all(k.split(":",1)[1] in flags for k in b["members"]))
    for active in flags.values():
        require(set(active)!={"no_error","no_center"})


class Shapes(StyleLibrary):
    validator = staticmethod(check)

    def __init__(self,directory):
        super().__init__(directory)
        self.path = self.directory/"native-shapes-v1.json"
        self.lock_path = self.directory/".native-shapes-v1.lock"


def remap(source,dest,mapping):
    """Allocate fresh identities when repeating the same template across categories."""
    ids = {}
    for item in source.get("extra",[]):
        if item["group"] in mapping:
            clone = dict(deepcopy(item),group=mapping[item["group"]])
            if "uid" in item:
                clone["uid"] = ids["@"+item["uid"]] = uuid4().hex
            dest.setdefault("extra",[]).append(clone)
    used = {b["name"].casefold() for b in dest.get("bundles",[])}
    for group in source.get("bundles",[]):
        parts = [k.split(":",1) for k in group["members"]]
        if not all(name in mapping for _,name in parts):
            continue
        members = [("@"+ids[r] if r.startswith("@") else r)+":"+mapping[n] for r,n in parts]
        label = group["name"]
        i = 1
        while label.casefold() in used:
            i += 1
            label = group["name"][:72]+f" ({i})"
        used.add(label.casefold())
        dest.setdefault("bundles",[]).append(dict(group,name=label,members=members))


def capture(obj,names):
    fine = obj.get("appearance",{}).get("fine",{})
    src = fine.get("native",{})
    mapping = {n:str(i) for i,n in enumerate(names)}
    native = dict(groups={})
    result = dict(layers={},native=native,symbols={})
    for name,slot in mapping.items():
        result["layers"][slot] = list(layers(obj,name))
        symbols = fine.get("symbols",{})
        point = {**symbols.get("",{}),**symbols.get(name,{})}
        if point:
            result["symbols"][slot] = point
        roles = native["groups"][slot] = deepcopy(src.get("groups",{}).get(name,{}))
        if "composition" in fine:
            series = fine["composition"]["groups"].get(name,default_group(name))
            for role,(w,x,z) in series["layers"].items():
                spec = roles.setdefault(role,{})
                spec.update(scale=round(100*w),shift=round(100*x))
                spec.setdefault("z",z*3)
            roles["points"]["packing"] = series["points"]
    remap(src,native,mapping)
    check(result)
    return result


def apply_recipe(fine,targets,recipe):
    check(recipe)
    n = len(recipe["layers"])
    if not targets or len(set(targets))!=len(targets) or n not in (1,len(targets)):
        raise ValueError("多组模板需要与目标组数一致，单组模板可应用到任意多组")
    return apply_mapping(fine,{t:str(i%n) for i,t in enumerate(targets)},recipe)


def apply_mapping(fine,selection,recipe):
    """Each target gets one source slot. Pair repeated bundles by occurrence."""
    check(recipe)
    if not selection or any(not t or s not in recipe["layers"] for t,s in selection.items()):
        raise ValueError("请至少选择一个目标组和有效的模板组")
    targets = list(selection)
    copies = {}
    for name,slot in selection.items():
        copies.setdefault(slot,[]).append(name)
    source = recipe["native"]
    for bundle in source.get("bundles",[]):
        counts = {len(copies.get(k.split(":",1)[1],[])) for k in bundle["members"]}
        if len(counts)>1:
            raise ValueError("跨组编组「"+bundle["name"]+"」的各来源组需映射相同次数")
    result = deepcopy(fine)
    dest = result.setdefault("native",{})
    keep = []
    for bundle in dest.get("bundles",[]):
        labels = {k.split(":",1)[1] for k in bundle["members"]}
        if not labels.intersection(targets):
            keep.append(bundle)
        elif bundle["locked"] or labels.difference(targets):
            raise ValueError("请先解锁或解开跨目标的编组「"+bundle["name"]+"」")
    dest["bundles"] = keep
    dest["extra"] = [e for e in dest.get("extra",[]) if e["group"] not in targets]
    for target,slot in selection.items():
        flags = result.setdefault("layers",{})[target] = list(recipe["layers"][slot])
        roles = dest.setdefault("groups",{})[target] = deepcopy(source.get("groups",{}).get(slot,{}))
        if slot in recipe["symbols"]:
            result.setdefault("symbols",{})[target] = deepcopy(recipe["symbols"][slot])
        else:
            result.get("symbols",{}).pop(target,None)
        if "composition" in result:
            cfg = result["composition"]
            if cfg.get("mode")=="stack" and ("bar" not in flags or set(flags)&{"box","points","density"} or
                    any(e["group"]==slot and not e.get("hidden") and e["role"] not in ("center","bar","error")
                        for e in source.get("extra",[]))):
                raise ValueError("模板与目标的堆叠设计不兼容")
            series = cfg["groups"].setdefault(target,default_group(target))
            for role,values in series["layers"].items():
                spec = roles.get(role,{})
                values[:2] = [spec.get("scale",100)/100,spec.get("shift",0)/100]
            series["points"] = roles.get("points",{}).get("packing","jitter")
        else:
            for spec in roles.values():
                if spec.keys() & {"scale","shift","packing"}:
                    spec["aligned"] = True
    for i in range(max(map(len,copies.values()))):
        remap(source,dest,{slot:names[i] for slot,names in copies.items() if i<len(names)})
    if not result.get("symbols"):
        result.pop("symbols",None)
    validate_fine(result)
    return result
