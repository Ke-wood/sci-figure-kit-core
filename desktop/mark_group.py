"""Selection-only editing in categorical slots. Never pool groups or change Y."""
from copy import deepcopy
from collections import defaultdict
from composition import default_group
from mark_drag import binding,constrain,store_position,bounds
from native_ui import publish

ORDER = ("density","bar","box","center","error","points")
ACTIONS = {"even":"等间距","right":"左琴 · 右点","left":"左点 · 右琴","zone_left":"仅排左区","zone_right":"仅排右区","middle":"对齐组中心"}


def keys(page):
    return [k for k in page.marks if ("native",k) in page.fixed_selection]


def select(page,items):
    from native_bundles import expanded
    items = expanded(page.panel.fine.data,items)
    page.fixed_selection = {("native",k) for k in items if k in page.marks}
    page.chosen.clear()
    page.update()


def translated(fine,items,delta):
    """Intersect movement ranges first so no member gets clamped separately."""
    limits = []
    for key in items:
        role,x,w,series = binding(fine,key)
        edge = constrain(role,100,w,False,series)[0]
        limits.append((-edge-x,edge-x))
    lo,hi = max(a for a,b in limits),min(b for a,b in limits)
    return max(lo,min(hi,delta))


def translate(page,items,delta):
    if not delta or not page.active() or not all(k in page.marks for k in items):
        return
    fine = deepcopy(page.panel.fine.data)
    for key in items:
        _,x,w,_ = binding(fine,key)
        store_position(fine,key,x+delta,w)
    publish(page.panel,fine)


def settings(fine,key):
    role,name = key.split(":",1)
    native = fine.setdefault("native",{})
    if role.startswith("copy"):
        return native["extra"][int(role[4:])]["style"]
    return native.setdefault("groups",{}).setdefault(name,{}).setdefault(role,{})


def arranged(fine,items,action):
    if action not in ACTIONS:
        raise ValueError("未知排布方式")
    from native_bundles import editable
    editable(fine,items)
    result = deepcopy(fine)
    groups = defaultdict(list)
    for key in items:
        groups[key.split(":",1)[1]].append(key)
    if not groups:
        raise ValueError("请先选择可见原生图层")
    if action=="even" and not any(len(g)>1 for g in groups.values()):
        raise ValueError("等间距需要在同一组选择至少两层")
    for name,group in groups.items():
        props = {k:binding(fine,k) for k in group}
        group.sort(key=lambda k:(props[k][1],ORDER.index(props[k][0]),k))
        count = len(group)
        if action=="even":
            if count<2:
                continue
            # Even step in integer percentage points, preserving the current widths.
            step = max(1,60//(count-1))
            while step:
                start = -(step*(count-1)//2)
                if all(constrain(r,start+i*step,w,False,s)[0]==start+i*step
                       for i,(r,x,w,s) in enumerate(props[k] for k in group)):
                    break
                step -= 1
            if not step:
                raise ValueError("图层过宽，无法等距排布，请缩窄或减少所选图层")
        for i,key in enumerate(group):
            role,x,w,series = props[key]
            spec = settings(result,key)
            if not series and not key.startswith("copy"):
                spec["aligned"] = True
            if action=="even":
                x = start+i*step
            elif action in ("zone_left","zone_right"):
                if count>6:
                    raise ValueError("半区排布每组最多选六层，请分批调整")
                # Centers span one half-slot. Keep each layer within its lane.
                sign = -1 if action=="zone_left" else 1
                lane = 36/count
                x = round(sign*23+(i-(count-1)/2)*lane)
                radius = dict(density=39,points=31,box=16,bar=34).get(role,9)
                w = min(w,max(10,int(.42*lane*100/radius)))
                x,w = constrain(role,x,w,False,series)
            elif action=="middle":
                x = 0
            else:
                sign = 1 if action=="right" else -1
                x,w = dict(density=(-11,82),points=(19,80),box=(0,46),
                           center=(10,76),error=(10,60),bar=(0,35))[role]
                x *= sign
                if role=="points":
                    if "density:"+name not in group:
                        prior = (fine.get("composition",{}).get("groups",{}).get(name,{}).get("points")
                                 if series else spec.get("packing"))
                        if "half" in fine.get("layers",{}).get(name,[]):
                            settings(result,"density:"+name).setdefault("wing","right" if prior=="left" else "left")
                    if series:
                        result["composition"]["groups"].setdefault(name,default_group(name))["points"] = action
                    else:
                        spec["packing"] = action
                if role=="density":
                    spec["wing"] = "left" if sign==1 else "right"
            store_position(result,key,x,w)
    return result


def apply(page,action):
    if not page.active() or not page.native_mode or not page.panel.isEnabled():
        return
    from direct_edit import dismiss
    dismiss(page)
    try:
        publish(page.panel,arranged(page.panel.fine.data,keys(page),action))
    except ValueError as exc:
        page.panel.note.setText(str(exc))


def menu(page,pos):
    from direct_edit import dismiss,Palette
    dismiss(page)
    count = len(keys(page))
    if not count:
        return
    bar = page.palette_bar = Palette(page)
    bar.add("等间距",lambda:apply(page,"even"))
    bar.add(f"分区 ×{count}",options=[(v,lambda k=k:apply(page,k)) for k,v in ACTIONS.items() if k!="even"])
    bar.add("取消选择",lambda:select(page,[]))
    bar.present(pos,page.hits)


def sweep(page,rect,add):
    picked = [k for k in page.marks if rect.contains(bounds(page,k).center())]
    select(page,(keys(page) if add else [])+picked)
    if len(keys(page))>1:
        menu(page,rect.topRight())
