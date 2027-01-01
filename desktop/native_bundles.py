"""Graph-local membership. Copy indices are transient, so persist UUIDs instead."""
from copy import deepcopy
import re
from uuid import uuid4

ROLES = ("points","box","density","bar","center","error")


def validate_bundles(native):
    copies = {}
    for item in native.get("extra",[]):
        if "uid" in item:
            uid = item["uid"]
            if not isinstance(uid,str) or not re.fullmatch("[a-f0-9]{32}",uid) or uid in copies:
                raise ValueError("图层副本标识无效或重复")
            copies[uid] = item["group"]
    groups = native.get("bundles",[])
    if not isinstance(groups,list) or len(groups)>128:
        raise ValueError("编组列表无效")
    seen,names = set(),set()
    for group in groups:
        if not isinstance(group,dict) or set(group)!={"name","locked","members"} or type(group["locked"])!=bool:
            raise ValueError("图层编组字段无效")
        name = group["name"]
        if not isinstance(name,str) or not name.strip() or name.strip()!=name or not name.isprintable() or len(name)>80 or name.casefold() in names:
            raise ValueError("编组名称须唯一，长度为 1–80 个字符")
        names.add(name.casefold())
        keys = group["members"]
        if not isinstance(keys,list) or not 2<=len(keys)<=128:
            raise ValueError("每个编组需要 2–128 个成员")
        for key in keys:
            if not isinstance(key,str) or ":" not in key or key in seen:
                raise ValueError("成员无效或已在另一编组内，请先解组")
            role,label = key.split(":",1)
            if not label or (role not in ROLES and not (role.startswith("@") and copies.get(role[1:])==label)):
                raise ValueError("找不到编组成员，移除副本前请先解组")
            seen.add(key)


def membership(fine):
    native = fine.get("native",{})
    refs = {"@"+item["uid"]:"copy"+str(i) for i,item in enumerate(native.get("extra",[])) if "uid" in item}
    found = {}
    for group in native.get("bundles",[]):
        for member in group["members"]:
            role,name = member.split(":",1)
            found[refs.get(role,role)+":"+name] = group
    return found


def expanded(fine,items):
    table = membership(fine)
    result = set(items)
    names = {table[k]["name"] for k in result if k in table}
    return result|{k for k,g in table.items() if g["name"] in names}


def editable(fine,items):
    index = membership(fine)
    for key in items:
        if key in index and index[key]["locked"]:
            raise ValueError("请先解锁编组「"+index[key]["name"]+"」的位置")


def manage(fine,operation,name,items=(),new_name=""):
    result = deepcopy(fine)
    native = result.setdefault("native",{})
    bundles = native.setdefault("bundles",[])
    if operation=="create":
        keys = []
        for key in items:
            role,label = key.split(":",1)
            if role.startswith("copy"):
                copy = native["extra"][int(role[4:])]
                role = "@"+copy.setdefault("uid",uuid4().hex)
            keys.append(role+":"+label)
        bundles.append(dict(name=name.strip(),locked=False,members=keys))
    else:
        group = next((g for g in bundles if g["name"]==name),None)
        if not group:
            raise ValueError("请先选择编组")
        if operation=="rename":
            group["name"] = new_name.strip()
        elif operation=="lock":
            group["locked"] = not group["locked"]
        elif operation=="remove":
            bundles.remove(group)
        else:
            raise ValueError("无效的编组操作")
    if not bundles:
        native.pop("bundles")
    validate_bundles(native)
    return result


def guard_positions(old,new):
    """Protect native geometry and stacking while leaving cosmetic changes available."""
    from mark_drag import binding
    def signatures(fine):
        native = fine.get("native",{})
        for key,group in membership(fine).items():
            if not group["locked"]:
                continue
            role,name = key.split(":",1)
            if role.startswith("copy"):
                item = native["extra"][int(role[4:])]
                spec = item["style"]
                identity = "@"+item["uid"]
            else:
                spec = native.get("groups",{}).get(name,{}).get(role,{})
                identity = key
            yield identity,(binding(fine,key),*[spec.get(k) for k in ("z","packing","wing","aligned")])
    if old.get("native",{}).get("bundles")==new.get("native",{}).get("bundles"):
        if dict(signatures(old))!=dict(signatures(new)):
            raise ValueError("请先解锁编组再调整位置或层级")
