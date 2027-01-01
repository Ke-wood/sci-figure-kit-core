"""Transient horizontal native-layer manipulation. Commit once on release."""
from copy import deepcopy
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPen
from PySide6.QtWidgets import QApplication
from alignment import preferences,draw_guides
from native_layers import LABELS
from composition import default_group


def binding(fine,key):
    role,name = key.split(":",1)
    native = fine.get("native",{})
    if role.startswith("copy"):
        item = native["extra"][int(role[4:])]
        role,s = item["role"],item["style"]
    elif fine.get("composition"):
        g = fine["composition"]["groups"].get(name,default_group(name))
        w,x,_ = g["layers"][role]
        return role,x*100,w*100,True
    else:
        s = native.get("groups",{}).get(name,{}).get(role,{})
    return role,s.get("shift",0),s.get("scale",100),False


def change(page,key,x,w):
    from native_ui import publish
    if not page.active() or key not in page.marks:
        return
    panel = page.panel
    fine = deepcopy(panel.fine.data)
    store_position(fine,key,x,w)
    publish(panel,fine)


def store_position(fine,key,x,w):
    role,name = key.split(":",1)
    if role.startswith("copy"):
        s = fine["native"]["extra"][int(role[4:])]["style"]
    elif fine.get("composition"):
        g = fine["composition"]["groups"].setdefault(name,default_group(name))
        g["layers"][role][:2] = [w/100,x/100]
        return
    else:
        s = fine.setdefault("native",{}).setdefault("groups",{}).setdefault(name,{}).setdefault(role,{})
    for k,v,base in (("shift",x,0),("scale",w,100)):
        if v==base:
            s.pop(k,None)
        else:
            s[k] = int(v)


def constrain(role,shift,scale,resize,series=False):
    if series:
        return max(-100,min(100,shift)),max(5,min(200,scale))
    radius = {"bar":34,"density":39,"points":31,"box":16}.get(role,0)
    limit = 35 if resize else min(35,(5000-scale*radius)//100)
    shift = max(-limit,min(limit,shift))
    maximum = min(120,(5000-abs(shift)*100)//radius) if radius else 120
    return shift,max(10,min(maximum,scale))


def bounds(page,key):
    return page.box(("native",key,page.marks[key][2],""))


def selected(page):
    return next((k for k in page.marks if ("native",k) in page.fixed_selection),None)


def knobs(box):
    y = box.center().y()
    return [QRectF(x-5,y-5,10,10) for x in (box.left()-7,box.right()+7)]


def pick(page,pos,prefer=True):
    keys = [key for key in page.marks if bounds(page,key).adjusted(-3,-3,3,3).contains(pos)]
    if prefer:
        active = [k for k in keys if ("native",k) in page.fixed_selection]
        if active:
            keys = active
    def rank(key):
        b = bounds(page,key)
        image = page.marks[key][-1].toImage()
        x = int((pos.x()-b.left())*image.width()/b.width())
        y = int((pos.y()-b.top())*image.height()/b.height())
        ink = any(image.pixelColor(i,j).alpha() for i in range(max(0,x-3),min(image.width(),x+4))
                  for j in range(max(0,y-3),min(image.height(),y+4)))
        return (not ink,b.width()*b.height())
    return min(keys,key=rank,default=None)


def begin(page,event):
    if not page.panel.isEnabled():
        return False
    pos = event.position()
    from mark_group import keys,select,menu
    current = keys(page)
    multi = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier))
    key = selected(page)
    edge = 0
    if key and not multi and len(current)==1:
        for sign,rect in zip((-1,1),knobs(bounds(page,key))):
            if rect.contains(pos):
                edge = sign
    if not edge:
        hit = page.hit(pos)
        if hit and hit[0] in ("sig","text","title","legend","axis","hybrid"):
            return False
        key = pick(page,pos,not multi)
    if not key:
        return False
    if multi and key in current:
        from native_bundles import expanded
        remove = expanded(page.panel.fine.data,[key])
        select(page,[k for k in current if k not in remove])
        page.click_pos = None
        if len(keys(page))>1:
            menu(page,pos)
        return True
    if key not in current:
        select(page,current+[key] if multi else [key])
    else:
        select(page,current)
    page.click_pos = page.hover = None
    from native_bundles import editable
    try:
        editable(page.panel.fine.data,keys(page))
    except ValueError as exc:
        page.panel.note.setText(str(exc))
        return True
    role,x,w,series = binding(page.panel.fine.data,key)
    page.mark_drag = dict(key=key,start=pos,edge=edge,role=role,old=(x,w),new=(x,w),
                          series=series,guide=None,box=bounds(page,key),items=keys(page),marks=page.marks)
    page.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ClosedHandCursor)
    page.update()
    return True


def move(page,event):
    d = page.mark_drag
    if d.get("marks",page.marks) is not page.marks or any(k not in page.marks for k in d.get("items",())):
        page.cancel_marks()
        page.update()
        return
    dx = event.position().x()-d["start"].x()
    key = d["key"]
    box = bounds(page,key)
    x,w = d["old"]
    origin,step = page.marks[key][:2]
    frame = page.frame()
    unit = step*frame.width()
    d["guide"] = None
    if abs(dx)>=QApplication.startDragDistance():
        d["started"] = True
    if not d.get("started") or unit<1:
        d.update(new=(x,w),box=box)
        page.update()
        return
    center = frame.left()+origin*frame.width()+unit*x/100
    nx,nw = x,w
    if d["edge"]:
        arm = max(8,abs((box.right() if d["edge"]>0 else box.left())-center))
        nw = round(w*(1+d["edge"]*dx/arm))
    else:
        nx = round(x+100*dx/unit)
        guides,snap = preferences(page)
        if (guides or snap) and not event.modifiers() & Qt.KeyboardModifier.AltModifier:
            targets = [0]+[binding(page.panel.fine.data,k)[1] for k in page.marks
                           if k!=key and k not in d.get("items",()) and k.split(":",1)[1]==key.split(":",1)[1]]
            near = min(targets,key=lambda v:abs(v-nx))
            if abs(near-nx)*unit/100<=4:
                if snap:
                    nx = round(near)
                if guides:
                    d["guide"] = center+(near-x)*unit/100
    nx,nw = constrain(d["role"],nx,nw,bool(d["edge"]),d["series"])
    if len(d.get("items",()))>1:
        from mark_group import translated
        shift = translated(page.panel.fine.data,d["items"],round(nx-x))
        if abs(shift-(nx-x))>.001:
            d["guide"] = None
        nx = x+shift
    ratio = nw/w
    box.setRect(center+(nx-x)*unit/100+(box.left()-center)*ratio,box.y(),box.width()*ratio,box.height())
    d.update(new=(nx,nw),box=box)
    page.update()


def release(page,event):
    if event.button()!=Qt.MouseButton.LeftButton:
        return
    move(page,event)
    if not page.mark_drag:
        return
    d,page.mark_drag = page.mark_drag,None
    page.unsetCursor()
    page.update()
    if not page.active():
        return
    key = d["key"]
    if len(d["items"])>1:
        from mark_group import translate,menu
        if d["new"]!=d["old"]:
            translate(page,d["items"],d["new"][0]-d["old"][0])
        elif not d.get("started"):
            menu(page,event.position())
        return
    if d["new"]!=d["old"]:
        change(page,key,*d["new"])
    elif d.get("started"):
        return
    else:
        from direct_edit import Palette
        bar = page.palette_bar = Palette(page)
        bar.add(LABELS[d["role"]]+"属性",lambda:page.panel.inspect(("native",key,[],"")))
        bar.add("居中",lambda:change(page,key,0,d["old"][1]))
        bar.add("默认宽度",lambda:change(page,key,*constrain(d["role"],d["old"][0],100,False,d["series"])))
        bar.add("归位",lambda:change(page,key,0,100))
        bar.present(event.position(),page.hits)


def paint(page,p):
    from mark_group import keys
    items = keys(page)
    d = page.mark_drag
    if d and d["marks"] is not page.marks:
        return
    key = d["key"] if d else selected(page)
    if not key:
        return
    box = d["box"] if d else bounds(page,key)
    p.save()
    if len(items)>1:
        delta = d["new"][0]-d["old"][0] if d else 0
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#06796f"),2))
        for k in items:
            if k==key:
                continue
            b = bounds(page,k).translated(page.marks[k][1]*page.frame().width()*delta/100,0)
            if delta:
                pix = page.marks[k][-1]
                p.setOpacity(.85)
                p.drawPixmap(b,pix,QRectF(pix.rect()))
                p.setOpacity(1)
            p.drawRect(b.adjusted(-2,-2,2,2))
    if d and d["new"]!=d["old"]:
        image = page.marks[key][-1]
        p.setOpacity(.85)
        p.drawPixmap(box,image,QRectF(image.rect()))
        p.setOpacity(1)
        draw_guides(p,page.frame(),(d["guide"],None))
        x,w = d["new"]
        label = f'{LABELS[d["role"]]}   横移 {x:+g}%   宽度 {w:g}%'
        if len(items)>1:
            label = f'{len(items)} 层   横移 {delta:+g}%'
        width = p.fontMetrics().horizontalAdvance(label)+20
        rect = QRectF(max(2,min(page.width()-width-2,box.center().x()-width/2)),
                      max(2,min(page.height()-30,box.top()-35)),width,26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#174956"))
        p.drawRoundedRect(rect,5,5)
        p.setPen(QColor("white"))
        p.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
    p.setPen(QPen(QColor("#06796f"),1,Qt.PenStyle.DashLine))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(box.adjusted(-2,-2,2,2))
    p.setPen(QPen(QColor("white"),1))
    p.setBrush(QColor("#087d74"))
    for rect in knobs(box) if len(items)==1 else ():
        p.drawRoundedRect(rect,2,2)
    p.restore()
