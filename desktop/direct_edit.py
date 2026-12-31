"""Transient controls for graph and Layout canvases. All writes use native history."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtWidgets import QFrame,QHBoxLayout,QToolButton,QMenu
from canvas_edit import apply_labels,formatting,edit,editable
from canvas_controls import SHAPES


class Palette(QFrame):
    def __init__(self,page):
        super().__init__(page)
        self.setObjectName("canvasPalette")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(5,4,5,4)
        self.row.setSpacing(3)
        self.page = page
        self.hide()

    def add(self,title,fn=None,options=None):
        b = QToolButton(self)
        b.setText(title)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if options:
            menu = QMenu(b)
            for name,callback in options:
                menu.addAction(name,lambda checked=False,f=callback:self.invoke(f))
            b.setMenu(menu)
            b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        else:
            b.clicked.connect(lambda:self.invoke(fn))
        self.row.addWidget(b)

    def invoke(self,fn):
        self.hide()
        p = self.page
        if (p.doc.tabs.currentWidget() is p if hasattr(p,"doc") else p.active()):
            fn()

    def present(self,pos,hits=()):
        self.add("×",self.hide)
        self.adjustSize()
        x = max(2,min(int(pos.x()-self.width()/2),self.page.width()-self.width()-2))
        top = int(pos.y())-self.height()
        bottom = int(pos.y())
        limit = self.page.height()-self.height()-3
        choices = [y for gap in (22,46,78) for y in (top-gap,bottom+gap) if 3<=y<=limit]
        y = choices[0] if choices else max(3,min(top-15,limit))
        if choices and 0<len(hits)<=1000:
            avoid = ("point","error","text","sig","legend")
            if getattr(self.page,"native_mode",False):
                avoid += ("group","native")
            boxes = [self.page.box(h) for h in hits if h[0] in avoid]
            def overlaps(candidate):
                rect = QRectF(x-4,candidate-4,self.width()+8,self.height()+8)
                return sum(rect.intersects(box) for box in boxes)
            y = min(choices,key=overlaps)
        self.move(x,y)
        self.show()
        self.raise_()


def dismiss(page):
    old = getattr(page,"palette_bar",None)
    if old:
        old.hide()
        old.deleteLater()
        page.palette_bar = None


def capture_canvas(page):
    bar = getattr(page,"palette_bar",None)
    visible = bar and bar.isVisible()
    if visible:
        bar.hide()
    try:
        return page.grab()
    finally:
        if visible:
            bar.show()


def graph(page,item,pos):
    dismiss(page)
    if not item or not page.active() or not page.panel.isEnabled():
        return
    kind,key,_,label = item
    panel = page.panel
    fine = panel.fine
    bar = page.palette_bar = Palette(page)
    bar.add("属性",lambda:panel.inspect(item))
    if kind in ("text","title","sig","legend"):
        keys = {h[1] for h in page.selected_hits()} or {key}
        if len(keys)==1 and editable(item):
            bar.add("改文字",lambda:edit(page,item))
        bar.add("格式" if len(keys)==1 else f"格式 ×{len(keys)}",lambda:formatting(page,keys))
        bold = not all(fine.data.get("labels",{}).get(k,{}).get("bold") for k in keys)
        bar.add("加粗" if bold else "常规",lambda:apply_labels(page,keys,{"bold":bold}))
        def reset():
            moves = {k:v for k,v in fine.data.get("moves",{}).items() if k not in keys}
            fine.set_value("moves",moves)
            fine.positions.bind(page,key)
        if keys.intersection(fine.data.get("moves",{})):
            bar.add("归位",reset)
    if kind=="point" and fine.section.findData(4)>=0:
        scope = fine.symbols.scope.findData(key)
        if scope>=0:
            def shape(value):
                fine.symbols.scope.setCurrentIndex(scope)
                fine.symbols.change("shape",value)
            bar.add("点形",options=[(name,lambda v=k:shape(v)) for k,name in SHAPES.items()])
            bar.add("填充",lambda:(fine.symbols.scope.setCurrentIndex(scope),fine.symbols.pick("fill")))
    if kind in ("point","group") and fine.group.findText(key)>=0:
        bar.add("组色",lambda:(fine.group.setCurrentText(key),fine.pick(True)))
    if kind=="error" and fine.section.findData(2)>=0:
        bar.add("线色",lambda:fine.pick(False))
        if fine.forms[2].isRowVisible(fine.line):
            bar.add("线型",options=[(fine.line.itemText(i),lambda n=i:fine.line.setCurrentIndex(n))
                                   for i in range(fine.line.count())])
    if kind=="axis":
        bar.add("隐藏网格" if panel.grid.isChecked() else "显示网格",panel.grid.click)
    bar.present(pos,page.hits)


def layout(page,pos):
    dismiss(page)
    if not page.selected:
        return
    tools = page.doc.layout_tools
    bar = page.palette_bar = Palette(page)
    bar.add("位置",lambda:page.doc.side.widget(0).jump(3))
    if len(page.selected)==1:
        uid = page.item["panels"][next(iter(page.selected))]["graph"]
        bar.add("源图",lambda:page.doc.tabs.setCurrentWidget(page.doc.pages[uid]))
    else:
        bar.add("对齐",options=[(tools.mode.itemText(i),lambda n=i:page.viewport_state.align(n))
                             for i in range(tools.mode.count())])
    bar.add("坐标轴",options=[("联动 "+axis.upper()+" 轴",lambda a=axis:tools.safe(lambda:tools.edit_axis(a)))
                             for axis in ("x","y")])
    bar.present(pos)


def nudge(page,event):
    k = Qt.Key
    delta = {k.Key_Left:(-1,0),k.Key_Right:(1,0),k.Key_Up:(0,-1),k.Key_Down:(0,1)}.get(event.key())
    if not delta or page.drag or event.modifiers() not in (Qt.KeyboardModifier.NoModifier,Qt.KeyboardModifier.ShiftModifier):
        return False
    fast = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
    if hasattr(page,"doc"):
        if not page.selected or page.notes.start is not None:
            return False
        panels = page.item["panels"].copy()
        selected = [panels[i] for i in page.selected]
        dx,dy = [v*(1 if fast else .1) for v in delta]
        for axis,dim,limit,step in (("x","w","width",dx),("y","h","height",dy)):
            step = max(-min(p[axis] for p in selected),min(step,page.item[limit]-max(p[axis]+p[dim] for p in selected)))
            for i in page.selected:
                panels[i] = dict(panels[i],**{axis:round(panels[i][axis]+step,7)})
        page.doc.layout_tools.safe(lambda:page.change(panels=panels))
    else:
        hits = page.selected_hits()
        if not hits or not page.active():
            return False
        box = page.union_box(hits[0])
        for h in hits[1:]:
            box = box.united(page.union_box(h))
        f = page.frame()
        dx,dy = [v*(10 if fast else 1) for v in delta]
        dx = min(max(0,f.right()-box.right()),max(min(0,f.left()-box.left()),dx))
        dy = min(max(0,f.bottom()-box.bottom()),max(min(0,f.top()-box.top()),dy))
        if dx or dy:
            page.panel.move_label(hits[0],dx/f.width(),dy/f.height())
    dismiss(page)
    return True
