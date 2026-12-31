"""Direct, undoable edits of project-owned overlay layers and SVG elements."""
from copy import deepcopy
from PySide6.QtCore import QByteArray,QPointF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QInputDialog,QColorDialog,QMessageBox
from hybrid import validate
from svg_model import edit_svg,parse,editable,standalone


def stack(page):
    return page.panel.fine.data.get("hybrid",[])


def ordered(layers):
    return sorted(range(len(layers)),key=lambda i:layers[i].get("z",20))


def commit(page,layers,slots):
    if not page.active():
        return
    validate(layers)
    page.fixed_selection = {("hybrid",str(i)) for i in slots}
    page.chosen.clear()
    page.panel.fine.set_value("hybrid",layers or None)


def change(page,op):
    layers = deepcopy(stack(page))
    ids = {int(k) for kind,k in page.fixed_selection if kind=="hybrid" and int(k)<len(layers)}
    if not ids:
        raise ValueError("请在图层树中选择自定义层")
    if op=="toggle":
        visible = not all(layers[i].get("visible",True) for i in ids)
        for i in ids:
            layers[i]["visible"] = visible
    elif op=="copy":
        new = set()
        for i in ordered(layers):
            if i in ids:
                layer = deepcopy(layers[i])
                layer["name"] = (layer.get("name") or layer["kind"])[:65]+" · 副本"
                new.add(len(layers))
                layers.append(layer)
        ids = new
    elif op=="alpha":
        value,ok = QInputDialog.getInt(page,"批量修改","不透明度 %",100,0,100)
        if not ok:
            return
        for i in ids:
            layers[i]["alpha"] = value/100
    else:
        order = ordered(layers)
        levels = [layers[i].get("z",20) for i in order]
        for pos in (range(len(order)-2,-1,-1) if op=="up" else range(1,len(order))):
            other = pos+(1 if op=="up" else -1)
            if order[pos] in ids and order[other] not in ids:
                order[pos],order[other] = order[other],order[pos]
        if order==ordered(layers):
            return
        ids = {j for j,i in enumerate(order) if i in ids}
        layers = [dict(layers[i],z=z) for i,z in zip(order,levels)]
    commit(page,layers,ids)


def borrow(page):
    doc = page.panel.doc
    options = {}
    for uid,item in doc.book.items.items():
        if uid==doc.current or item["kind"]!="graph":
            continue
        for i,layer in enumerate(item.get("appearance",{}).get("fine",{}).get("hybrid",[])):
            if layer.get("space")=="axes" and layer.get("axis",0)==0:
                title = layer.get("name") or layer["kind"]
                options[f"{item['name']}   /   {i+1} · {title}"] = layer
    if not options:
        raise ValueError("当前项目没有可复制的其他主轴相对坐标图层。数据坐标图层请先核对量纲。")
    key,ok = QInputDialog.getItem(page,"从其他图形复制","创建独立副本，不关联来源数据",list(options),0,False)
    if ok:
        layers = list(stack(page))
        commit(page,layers+[deepcopy(options[key])],{len(layers)})


def locate(page,point):
    """Match the renderer's aspect-preserving SVG placement, including zoom."""
    layers = stack(page)
    boxes = {int(k):page.box(h) for h in page.hits for kind,k in [h[:2]] if kind=="hybrid"}
    for slot in reversed(ordered(layers)):
        layer = layers[slot]
        rect = boxes.get(slot)
        if layer["kind"]!="svg" or not layer.get("visible",True) or rect is None or not rect.contains(point):
            continue
        root = parse(layer["svg"])
        svg = QSvgRenderer(QByteArray(standalone(root)))
        view = svg.viewBoxF()
        if not svg.isValid() or view.isEmpty():
            continue
        scale = min(rect.width()/view.width(),rect.height()/view.height())
        if scale<=0:
            continue
        pos = (point-rect.center())/scale+view.center()
        for node in reversed(list(editable(root))):
            key = node.get("id")
            if node.tag in ("svg","g") or node.get("display")=="none" or not svg.elementExists(key):
                continue
            transform = svg.transformForElement(key)
            bounds = transform.mapRect(svg.boundsOnElement(key))
            pad = 3/scale
            if bounds.adjusted(-pad,-pad,pad,pad).contains(pos):
                return slot,node,scale,transform
    return None


def modify(page,target,**fields):
    index,node,_,_ = target
    layers = list(stack(page))
    layers[index] = edit_svg(layers[index],[node.get("id")],**fields)
    commit(page,layers,[index])


def edit_at(page,pos):
    target = locate(page,pos)
    if not target:
        return False
    slot,node,_,_ = target
    original = stack(page)
    if node.tag=="text":
        text,ok = QInputDialog.getText(page,"SVG · "+node.get("id"),"文字",text=node.text or "")
        if not ok:
            return True
        fields = {"text":text}
    else:
        color = QColorDialog.getColor(parent=page,title="SVG · "+node.get("id"))
        if not color.isValid():
            return True
        field = "stroke" if node.tag in ("line","polyline") or node.get("fill")=="none" else "fill"
        fields = {field:color.name()}
    if stack(page)==original:
        modify(page,target,**fields)
    return True


def translate(page,target,delta):
    _,_,scale,transform = target
    inverse,ok = transform.inverted()
    if not ok:
        raise ValueError("当前 SVG 元素的父变换不可逆")
    local = inverse.map(delta/scale)-inverse.map(QPointF())
    modify(page,target,transform=f"translate({local.x():.6f} {local.y():.6f})")


def safe(page,fn):
    try:
        return fn()
    except (ValueError,IndexError,KeyError) as exc:
        QMessageBox.warning(page,"图层未修改",str(exc))
        return True
