"""Local editable SVG subset shared by Qt, SDK and the renderer. No resource loading."""
from copy import deepcopy
from functools import lru_cache
import math
import re
from xml.etree import ElementTree as ET

NS = "http://www.w3.org/2000/svg"
XL = "http://www.w3.org/1999/xlink"
SHAPES = set("rect circle ellipse line polyline polygon path".split())
PAINT = set(("fill stroke stroke-width stroke-linejoin stroke-linecap stroke-dasharray stroke-dashoffset "
             "stroke-opacity fill-opacity opacity font-size font-weight font-family font-style "
             "text-anchor visibility display").split())
ATTR = PAINT | set("id transform clip-path d x y x1 y1 x2 y2 points cx cy r rx ry width height".split())
NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
ID = r"[\w.:-]{1,160}"


def need(ok,msg="SVG 格式不受支持"):
    if not ok:
        raise ValueError(msg)


def scalar(v):
    s = str(v).strip()
    need(re.fullmatch(NUM+r"(?:px)?",s),"SVG 需要数值或 px 长度")
    n = float(s.removesuffix("px"))
    need(math.isfinite(n) and abs(n)<=1e7)
    return n


def numbers(v):
    return [scalar(x) for x in re.split(r"[,\s]+",v.strip()) if x]


def transforms(v):
    while v.strip():
        m = re.match(r"[\s,]*(matrix|translate|rotate|scale|skewX|skewY)\s*\(([^()]*)\)",v)
        need(m,"SVG 变换格式错误")
        name = m[1]
        args = numbers(m[2])
        need(len(args) in dict(matrix=[6],translate=[1,2],scale=[1,2],rotate=[1,3],skewX=[1],skewY=[1])[name])
        yield name,args
        v = v[m.end():]


def style(v):
    out = {}
    for pair in v.split(";"):
        if not pair.strip():
            continue
        key,sep,value = pair.partition(":")
        need(sep and key.strip() in PAINT,"不支持 SVG 样式 "+key[:60])
        out[key.strip()] = value.strip()
    return out


def viewbox(root):
    if "viewBox" in root.attrib:
        box = numbers(root.get("viewBox"))
    else:
        box = [0,0,scalar(root.get("width",300)),scalar(root.get("height",150))]
    need(len(box)==4 and min(box[2:])>=.001,"无效 SVG viewBox")
    return box


def serialize(root):
    return ET.tostring(root,encoding="unicode")


def standalone(root):
    out = deepcopy(root)
    out.set("xmlns",NS)
    for n in out.iter("use"):
        n.set("{"+XL+"}href",n.attrib.pop("href"))
    ET.register_namespace("xlink",XL)
    return ET.tostring(out,encoding="utf-8")


def parse(raw):
    need(isinstance(raw,(bytes,str)) and len(raw)<=4000000,"SVG 限制为 4 MB")
    raw = raw.decode("utf-8-sig") if isinstance(raw,bytes) else raw
    raw = re.sub(r'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN"\s+"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">',"",raw)
    need(not re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?xml-stylesheet|\x00",raw,re.I),"SVG 禁止外部资源或实体")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("无效 SVG XML") from exc
    ids,refs,clips = {},[],[]
    count = 0
    defaults = {}
    def clean(n,depth):
        nonlocal count
        count += 1
        need(depth<=48 and count<=16000,"SVG 元素太多或嵌套过深")
        tag = n.tag = n.tag.removeprefix("{"+NS+"}")
        if depth and tag=="svg":
            a = n.attrib
            vx,vy,vw,vh = viewbox(n)
            w,h = scalar(a.pop("width",vw)),scalar(a.pop("height",vh))
            need(w>0 and h>0 and a.get("preserveAspectRatio","xMidYMid meet") in ("xMidYMid meet","xMidYMid"))
            dx,dy = scalar(a.pop("x",0)),scalar(a.pop("y",0))
            scale = min(w/vw,h/vh)
            for key in ("overflow","version","viewBox","preserveAspectRatio"):
                a.pop(key,None)
            a["transform"] = (a.get("transform","")+f" translate({dx+w/2} {dy+h/2}) scale({scale}) "
                              f"translate({-vx-vw/2} {-vy-vh/2})").strip()
            tag = n.tag = "g"
        need(tag in (SHAPES|{"g","defs","use","clipPath","text"} if depth else {"svg"}),"不支持 SVG 元素 "+tag[:70])
        a = n.attrib
        a.update(style(a.pop("style","")))
        if tag=="svg":
            a.pop("version",None)
            need(a.get("preserveAspectRatio","xMidYMid meet") in ("xMidYMid meet","xMidYMid"))
            a.pop("preserveAspectRatio",None)
            a["viewBox"] = " ".join(map(str,viewbox(n)))
            for key in ("width","height"):
                if key in a:
                    need(re.fullmatch(NUM+r"(?:px|pt|mm|cm|in|%)?",a[key]),"无效 SVG 尺寸")
        if tag=="use":
            if "{"+XL+"}href" in a:
                a["href"] = a.pop("{"+XL+"}href")
            need(re.fullmatch("#"+ID,a.get("href","")),"SVG 仅接受内部引用")
            refs.append(n)
        for k,v in list(a.items()):
            if tag=="svg" and k in ("width","height"):
                continue
            if k.startswith("data-") or k in ("aria-label","role","class","focusable","{http://www.w3.org/XML/1998/namespace}space"):
                if k not in ("data-sfk-role","data-sfk-method","data-sfk-source","data-sfk-unit"):
                    del a[k]
                continue
            need(k in ATTR or (k=="href" and tag=="use") or (k=="viewBox" and tag=="svg"),"不支持 SVG 属性 "+k[:60])
            if k=="clip-path":
                need(re.fullmatch(r"url\(#"+ID+r"\)",v))
                clips.append(v[5:-1])
            elif k=="id":
                need(re.fullmatch(ID,v) and v not in ids,"SVG ID 无效或重复")
                ids[v] = n
            elif k=="transform":
                need(len(v)<=2048 and len(list(transforms(v)))<=48)
            elif k in PAINT:
                need(len(v)<512 and not re.search(r"[{};@\\]|url\s*\(|javascript:|expression\(",v,re.I),"不支持 SVG 资源或脚本")
                if k in ("opacity","stroke-opacity","fill-opacity"):
                    need(0<=scalar(v)<=1)
                if k in ("stroke-width","font-size"):
                    need(0<=scalar(v)<=10000)
                if k in ("fill","stroke"):
                    need(re.fullmatch(r"#[a-fA-F0-9]{3,8}|[a-zA-Z]+|rgb\([\d., %]+\)",v),"仅支持纯色填充与描边")
            elif k not in ("viewBox","href"):
                if k in ("d","points"):
                    need(len(v)<=100000 and re.fullmatch(r"[MmZzLlHhVvCcSsQqTtAaEe0-9.+,\s-]*",v))
                else:
                    scalar(v)
        n.tail = None
        if tag=="text":
            need(len(n.text or "")<=4096,"SVG 文字过长")
        else:
            n.text = None
        for child in list(n):
            name = child.tag.removeprefix("{"+NS+"}")
            if name in ("metadata","title","desc","style"):
                if name=="style":
                    match = re.fullmatch(r"\s*\*\s*\{([^{}]*)\}\s*",child.text or "")
                    need(match,"请先将 SVG 样式表转换为内联样式")
                    defaults.update(style(match[1]))
                n.remove(child)
            else:
                need(tag in ("svg","g","defs","clipPath"),"请先展开 SVG 文字跨度或嵌套元素")
                clean(child,depth+1)
    clean(root,0)
    if defaults:
        for k,v in defaults.items():
            root.attrib.setdefault(k,v)
        return parse(serialize(root))
    for key in clips:
        target = ids.get(key)
        need(target is not None and target.tag=="clipPath" and len(target)==1 and target[0].tag=="rect"
             and not any("transform" in t.attrib or "clip-path" in t.attrib for t in (target,target[0])),
             "仅支持矩形裁剪")
    total = 0
    for n in refs:
        shape = ids.get(n.get("href")[1:])
        need(shape is not None and shape.tag in SHAPES and "clip-path" not in shape.attrib,"仅支持引用本地图元")
        total += len(shape.get("d",""))+len(shape.get("points",""))
    need(total<=12000000,"SVG 引用过多")
    seq = 0
    for n in root.iter():
        if "id" not in n.attrib:
            seq += 1
            while "v"+str(seq) in ids:
                seq += 1
            n.set("id","v"+str(seq))
    return root


@lru_cache(maxsize=8)
def checked(xml):
    need(isinstance(xml,str))
    parse(xml)
    return True


def editable(root):
    yield root
    for child in root:
        if child.tag not in ("defs","clipPath"):
            yield from editable(child)


def edit_svg(layer,ids,action="set",**changes):
    """Edit a copy by element IDs. Structural operations retain local coordinates."""
    out = deepcopy(layer)
    root = parse(out["svg"])
    index = {n.get("id"):n for n in editable(root)}
    parents = {child:n for n in index.values() for child in n}
    need(isinstance(ids,list) and ids and all(isinstance(i,str) and i in index for i in ids)
         and len(set(ids))==len(ids),"请选择有效的 SVG 元素")
    chosen = {index[k] for k in ids}
    nodes = []
    for key in ids:
        n = index[key]
        parent = parents.get(n)
        while parent is not None and parent not in chosen:
            parent = parents.get(parent)
        if parent is None:
            nodes.append(n)
    if action=="group":
        parent = parents.get(nodes[0])
        need(parent is not None and all(parents.get(n) is parent for n in nodes),"成组需要同级元素")
        ordered = [n for n in parent if n in chosen]
        pos = list(parent).index(ordered[0])
        group = ET.Element("g")
        for n in ordered:
            parent.remove(n)
            group.append(n)
        parent.insert(pos,group)
    elif action=="ungroup":
        need(len(nodes)==1 and nodes[0].tag=="g","请选择一个组")
        group = nodes[0]
        parent = parents[group]
        pos = list(parent).index(group)
        parent.remove(group)
        for i,n in enumerate(group):
            for k,v in group.attrib.items():
                if k=="transform":
                    n.set(k,(v+" "+n.get(k,"")).strip())
                elif k=="opacity":
                    n.set(k,str(scalar(v)*scalar(n.get(k,1))))
                elif k in PAINT or k=="clip-path":
                    n.attrib.setdefault(k,v)
            parent.insert(pos+i,n)
    elif action in ("raise","lower"):
        need(len(nodes)==1 and root not in nodes)
        n = nodes[0]
        parent = parents[n]
        pos = list(parent).index(n)
        parent.remove(n)
        parent.insert(max(0,pos+(1 if action=="raise" else -1)),n)
    else:
        need(action=="set" and changes)
        for n in nodes:
            for key,value in changes.items():
                if key=="text":
                    need(n.tag=="text" and isinstance(value,str),"请选择文字元素")
                    n.text = value
                elif key=="transform":
                    need(isinstance(value,str))
                    n.set(key,(value+" "+n.get(key,"")).strip())
                elif key in ("width","height","r","rx","ry"):
                    valid = {"rect":{"width","height","rx","ry"},"ellipse":{"rx","ry"},"circle":{"r"}}
                    need(key in valid.get(n.tag,set()) and scalar(value)>0,"所选元素不支持此尺寸")
                    n.set(key,str(value))
                elif key=="visible":
                    need(type(value) is bool)
                    n.set("display","inline" if value else "none")
                else:
                    need(key in PAINT,"不支持的 SVG 编辑属性")
                    for child in editable(n) if n.tag in ("svg","g") and key not in ("opacity","display") else [n]:
                        child.set(key,str(value))
    out["svg"] = serialize(parse(serialize(root)))
    return out


def svg_elements(layer):
    return [dict(id=n.get("id"),kind=n.tag,text=n.text or "",attributes={k:v for k,v in n.items()
             if k not in ("d","points")}) for n in editable(parse(layer["svg"]))]


def export_svg(layer):
    return standalone(parse(layer["svg"]))
