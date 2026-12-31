"""Independent page overlays. Coordinates are fractions of the printed page."""
from math import isfinite
import re

KINDS = dict(text="文字",arrow="箭头",line="连接线",box="矩形框",scale="比例尺",inset="局部放大")
PT = 25.4/72


def frame(item,anchor=None):
    if anchor is None:
        return 0,0,item["width"],item["height"]
    matches = [p for p in item["panels"] if p["graph"]==anchor]
    if len(matches)!=1:
        raise ValueError("标注需要唯一分图。请先解绑，或将重复源图另存为独立图形。")
    p = matches[0]
    return p["x"],p["y"],p["w"],p["h"]


def attach(item,n,anchor):
    x,y,w,h = geometry(item,n)
    a,b,W,H = frame(item,anchor)
    out = dict(n,x=(x-a)/W,y=(y-b)/H)
    if "dx" in out:
        out.update(dx=w/W,dy=h/H)
    if anchor is None:
        out.pop("anchor",None)
    else:
        out["anchor"] = anchor
    return out


def geometry(item,n):
    a,b,W,H = frame(item,n.get("anchor"))
    x,y = a+n["x"]*W,b+n["y"]*H
    w,h = n.get("dx",0)*W,n.get("dy",0)*H
    if n["kind"]=="scale":
        w = n["length"]/n["rate"]
    return x,y,w,h


def crop_rect(item,n):
    panels = [(i,p) for i,p in enumerate(item["panels"]) if p["graph"]==n["graph"]]
    if len(panels)!=1:
        raise ValueError("放大框需关联唯一分图，请先移除相关放大框")
    i,p = panels[0]
    margin = 6 if item["labels"] else 0
    from page_style import panel_height
    h = panel_height(item,p)-margin
    a,b,c,d = n["crop"]
    return i,(p["x"]+a*p["w"],p["y"]+margin+b*h,c*p["w"],d*h)


def validate_notes(item):
    notes = item.get("annotations",[])
    if type(notes)!=list or len(notes)>80:
        raise ValueError("最多 80 个标注")
    def number(v,lo,hi):
        if type(v) not in (float,int) or not lo<=v<=hi or not isfinite(v):
            raise ValueError("标注数值无效，请检查校准和位置")
    for n in notes:
        if type(n)!=dict or type(n.get("kind"))!=str or n["kind"] not in KINDS:
            raise ValueError("无效标注")
        kind = n["kind"]
        keys = {"text":{"text"},"scale":{"length","rate","text"},
                "inset":{"graph","crop","dx","dy"}}.get(kind,{"dx","dy"})
        if "anchor" in n:
            if not isinstance(n["anchor"],str) or not n["anchor"]:
                raise ValueError("标注绑定无效")
            keys.add("anchor")
        if set(n)!=keys|{"kind","x","y","color","font","stroke"}:
            raise ValueError("标注字段错误")
        if type(n["color"])!=str or not re.fullmatch("#[0-9a-fA-F]{6}",n["color"]):
            raise ValueError("请填写 #RRGGBB 颜色")
        number(n["font"],4,48)
        number(n["stroke"],.1,8)
        for k in ("x","y","dx","dy"):
            limit = 20 if "anchor" in n else 1
            number(n.get(k,0),-limit,limit)
        if "text" in keys:
            t = n["text"]
            if type(t)!=str or not t.strip() or not t.isprintable() or len(t)>120:
                raise ValueError("请填写文字或比例尺单位，最多 120 字")
        if kind=="scale":
            for k in ("length","rate"):
                number(n[k],.000001,1e8)
        if kind=="inset":
            crop = n["crop"]
            if type(crop)!=list or len(crop)!=4 or type(n["graph"])!=str:
                raise ValueError("放大框来源错误")
            for v in crop:
                number(v,0,1)
            a,b,c,d = crop
            if min(c,d)<=0 or max(a+c,b+d)>1.000001:
                raise ValueError("放大区域超出源图")
            crop_rect(item,n)
        x,y,w,h = geometry(item,n)
        if kind in ("inset","box") and min(w,h)<.5 or kind!="text" and max(abs(w),abs(h))<.5:
            raise ValueError("请拖出更大的区域")
        for v in (x,x+w):
            number(v,-1e-6,item["width"]+1e-6)
        for v in (y,y+h):
            number(v,-1e-6,item["height"]+1e-6)
