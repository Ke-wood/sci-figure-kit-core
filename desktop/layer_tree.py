"""An inspector for rendered handles. Selections never change data coordinates."""
from PySide6.QtCore import Qt,QRectF,QSignalBlocker,QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QTreeWidget,QTreeWidgetItem,
    QPushButton,QComboBox,QLabel,QRubberBand,QApplication)
from canvas_view import MOVABLE
from layout_geometry import ALIGN_MODES,align

ROLE = Qt.ItemDataRole.UserRole
NAMES = dict(native="原生图层 · 双击编辑",text="文字",title="标题",sig="显著性",legend="图例",axis="坐标轴",
             point="数据点",error="误差线",group="组",panel="分图",note="独立标注",hybrid="自定义层 · 上方在前")


def start(page,event):
    page.marquee = (event.position(),bool(event.modifiers() & (
        Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)))


def cancel(page):
    page.marquee = None
    if getattr(page,"rubber",None):
        page.rubber.hide()


def sweep(page,event,finish=False):
    if not getattr(page,"marquee",None):
        return False
    origin,add = page.marquee
    rect = QRectF(origin,event.position()).normalized()
    if not finish:
        if not getattr(page,"rubber",None):
            page.rubber = QRubberBand(QRubberBand.Shape.Rectangle,page)
        page.rubber.setGeometry(rect.toAlignedRect())
        page.rubber.show()
        return True
    cancel(page)
    if rect.width()+rect.height()<QApplication.startDragDistance():
        return False
    page.click_pos = None
    if hasattr(page,"selected"):
        picked = {i for i,p in enumerate(page.item["panels"]) if rect.contains(page.rect_for(p).center())}
        page.selected = page.selected|picked if add else picked
        page.sync()
    elif getattr(page,"native_mode",False):
        from mark_group import sweep as select_marks
        select_marks(page,rect,add)
    else:
        picked = {h[1] for h in page.hits if h[0] in MOVABLE and rect.contains(page.box(h).center())}
        page.chosen = page.chosen|picked if add else picked
        page.update()
    return True


def align_graph(page,mode):
    hits = {h[1]:h for h in page.selected_hits()}
    bounds = [page.union_box(h) for h in hits.values()]
    boxes = [dict(x=b.x(),y=b.y(),w=b.width(),h=b.height()) for b in bounds]
    target = align(boxes,set(range(len(boxes))),mode)
    f = page.frame()
    moves = page.panel.fine.data.get("moves",{}).copy()
    for key,old,new in zip(hits,boxes,target):
        x,y = moves.get(key,[0,0])
        pos = [round(x+(new["x"]-old["x"])/f.width(),7),
               round(y+(new["y"]-old["y"])/f.height(),7)]
        if any(abs(v)>1 for v in pos):
            raise ValueError("移动范围超出画布")
        moves[key] = pos
    page.panel.fine.set_value("moves",moves)


class Layers(QWidget):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.page = None
        self.signature = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        self.tree = QTreeWidget()
        self.tree.setSelectionMode(self.tree.SelectionMode.ExtendedSelection)
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setVerticalScrollMode(self.tree.ScrollMode.ScrollPerPixel)
        self.tree.setFixedHeight(182)
        self.tree.setIndentation(13)
        self.tree.itemSelectionChanged.connect(self.choose)
        self.tree.itemDoubleClicked.connect(lambda *_:self.edit())
        root.addWidget(self.tree)
        self.overlay_tools = QWidget()
        actions = QHBoxLayout(self.overlay_tools)
        actions.setContentsMargins(0,0,0,0)
        for title,op in (("上移","up"),("下移","down"),("显隐","toggle"),("复制","copy"),("透明度","alpha")):
            button = QPushButton(title)
            button.clicked.connect(lambda _,k=op:self.modify(k))
            actions.addWidget(button)
        root.addWidget(self.overlay_tools)
        self.borrow = QPushButton("从项目其他图形复制自定义层…")
        self.borrow.clicked.connect(lambda:self.modify("borrow"))
        root.addWidget(self.borrow)
        self.direct = QPushButton("图层直调 · 横向拖动 / 两侧手柄缩放")
        self.direct.setCheckable(True)
        self.direct.setObjectName("nativeDirect")
        self.direct.setToolTip("先选图层，再拖动位置或两侧手柄。Alt 暂停吸附，Esc 取消。原图保留作参照。")
        self.direct.toggled.connect(self.direct_mode)
        root.addWidget(self.direct)
        self.group_actions = QWidget()
        group_row = QHBoxLayout(self.group_actions)
        group_row.setContentsMargins(0,0,0,0)
        from mark_group import ACTIONS
        self.action = QComboBox()
        for key,title in ACTIONS.items():
            self.action.addItem(title,key)
        group_row.addWidget(self.action,1)
        for label,fn in (("排布",self.apply_marks),("全选层",self.all_marks)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            group_row.addWidget(button)
        root.addWidget(self.group_actions)
        self.group_actions.hide()
        self.bundle_button = QPushButton("编组与锁定…")
        self.bundle_button.clicked.connect(self.manage_bundles)
        self.shapes = QPushButton("个人图型…")
        self.shapes.clicked.connect(lambda:self.doc.graph_panel.styles.shapes())
        libraries = QHBoxLayout()
        libraries.addWidget(self.bundle_button)
        libraries.addWidget(self.shapes)
        root.addLayout(libraries)
        self.native_stack = QPushButton("原生图层 · 添加副本 / 拖拽排序 / 跨图复制…")
        self.native_stack.clicked.connect(self.organize)
        root.addWidget(self.native_stack)
        self.vector = QPushButton("SVG 直编 · 拖动元素 / 双击改字或颜色")
        self.vector.setCheckable(True)
        self.vector.toggled.connect(self.vector_mode)
        root.addWidget(self.vector)
        row = QHBoxLayout()
        root.addLayout(row)
        self.mode = QComboBox()
        for key,title in zip(ALIGN_MODES,("左对齐","右对齐","顶对齐","底对齐","水平居中","垂直居中","水平等距","垂直等距")):
            self.mode.addItem(title,key)
        row.addWidget(self.mode,1)
        for title,fn in (("对齐",self.arrange),("属性",self.edit)):
            b = QPushButton(title)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.note = QLabel()
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.timer = QTimer(self)
        self.timer.setInterval(160)
        self.timer.timeout.connect(self.sync)

    def showEvent(self,event):
        self.sync()
        self.timer.start()

    def hideEvent(self,event):
        self.timer.stop()
        if self.page is self.doc.tabs.currentWidget():
            self.direct.setChecked(False)
        self.vector.setChecked(False)

    def manage_bundles(self):
        from bundle_ui import Manager
        self.sync()
        if not self.layout_mode and self.page.active():
            Manager(self.page).exec()
            self.sync()

    def apply_marks(self):
        from mark_group import apply
        if self.page and not self.layout_mode:
            apply(self.page,self.action.currentData())

    def all_marks(self):
        from mark_group import select
        if self.page and not self.layout_mode and self.page.active():
            select(self.page,self.page.marks)
            self.sync()

    def direct_mode(self,on):
        p = self.doc.tabs.currentWidget()
        if not hasattr(p,"native_mode") or p.native_mode==on:
            return
        if on:
            self.vector.setChecked(False)
        self.group_actions.setVisible(on)
        p.native_mode = on
        p.mark_drag = None
        p.render_key = None
        p.fixed_selection.clear()
        p.chosen.clear()
        self.doc.redraw([self.doc.current])
        p.update()

    def vector_mode(self,on):
        if on:
            self.direct.setChecked(False)
        if self.page is not None:
            self.page.svg_mode = on
            self.page.svg_drag = None

    def organize(self):
        from native_stack import Stack
        self.sync()
        if not self.layout_mode and self.page is self.doc.tabs.currentWidget():
            Stack(self.page.panel).exec()
            self.sync()

    def modify(self,op):
        from overlay_edit import change,safe,borrow
        p = self.page
        if p is self.doc.tabs.currentWidget() and not self.layout_mode:
            safe(p,lambda:borrow(p) if op=="borrow" else change(p,op))
            self.sync()

    def sync(self):
        p = self.doc.tabs.currentWidget()
        if p is None or not (hasattr(p,"chosen") or hasattr(p,"selected")):
            return
        self.layout_mode = hasattr(p,"selected")
        if self.page is not p:
            self.vector.setChecked(False)
        from overlay_edit import stack,ordered
        layers = [] if self.layout_mode else stack(p)
        self.native_stack.setVisible(not self.layout_mode and bool(getattr(getattr(p.panel,"layers",None),"names",[])))
        self.direct.setVisible(not self.native_stack.isHidden())
        self.bundle_button.setVisible(not self.native_stack.isHidden())
        self.shapes.setVisible(not self.native_stack.isHidden() and self.doc.styles is not None)
        with QSignalBlocker(self.direct):
            self.direct.setChecked(getattr(p,"native_mode",False))
        self.group_actions.setVisible(self.direct.isChecked() and not self.direct.isHidden())
        self.overlay_tools.setVisible(bool(layers))
        self.borrow.setVisible(not self.layout_mode)
        self.vector.setVisible(any(v["kind"]=="svg" and v.get("visible",True) for v in layers))
        if self.vector.isHidden():
            self.vector.setChecked(False)
        if self.layout_mode:
            entries = {("panel",i):f"{i+1}  ·  "+self.doc.book.items[v["graph"]]["name"]
                       for i,v in enumerate(p.item["panels"])}
            entries.update({("note",i):n.get("text") or n["kind"] for i,n in enumerate(p.notes.data)})
            active = {("panel",i) for i in p.selected}
            if p.notes.index is not None:
                active.add(("note",p.notes.index))
        else:
            if not p.hits and self.doc.plot is p:
                p.panel.ensure_map(p)
            entries = {}
            self.handles = {}
            for i in reversed(ordered(layers)):
                layer = layers[i]
                label = ("● " if layer.get("visible",True) else "○ ")+(layer.get("name") or layer["kind"])
                ident = ("hybrid",str(i))
                entries[ident] = label
                self.handles[ident] = ("hybrid",str(i),[],label)
            if getattr(p.panel,"layers",None):
                from native_ui import entries as native_entries
                from native_bundles import membership
                groups = membership(p.panel.fine.data)
                for key,label in native_entries(p.panel):
                    if key in groups:
                        group = groups[key]
                        label += " · "+("锁定 " if group["locked"] else "")+group["name"]
                    ident = ("native",key)
                    entries[ident] = label
                    self.handles[ident] = ("native",key,[],label)
            for h in p.hits:
                kind,key,_,text = h
                ident = (kind,key)
                self.handles.setdefault(ident,h)
                entries.setdefault(ident,str(key) if kind in ("point","group") else str(text or key))
            active = {k for k in entries if k[0] in MOVABLE and k[1] in p.chosen}
            active.update(getattr(p,"fixed_selection",set()))
        signature = (p,tuple(entries.items()))
        with QSignalBlocker(self.tree):
            if self.signature!=signature:
                self.signature = signature
                self.page = p
                self.tree.clear()
                self.nodes = {}
                parents = {}
                for ident,label in entries.items():
                    kind = ident[0]
                    if kind not in parents:
                        node = parents[kind] = QTreeWidgetItem(self.tree,[NAMES.get(kind,kind)])
                        node.setFlags(node.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                        node.setExpanded(True)
                    child = self.nodes[ident] = QTreeWidgetItem(parents[kind],[" · ".join(label.splitlines())])
                    child.setToolTip(0,str(ident[1])+" · "+label)
                    child.setData(0,ROLE,ident)
            for ident,node in self.nodes.items():
                if node.isSelected()!=(ident in active):
                    node.setSelected(ident in active)
                    if ident in active:
                        self.tree.scrollToItem(node)
        if not self.note.property("warning"):
            self.note.setText(f"已选 {len(active)} 项 · 空白处拖框，Ctrl 追加" if entries else "等待画布元素")

    def choose(self):
        p = self.page
        if p is None or p is not self.doc.tabs.currentWidget():
            return
        from direct_edit import dismiss
        dismiss(p)
        self.note.setProperty("warning",False)
        if getattr(p,"mark_drag",None):
            p.cancel_marks()
        keys = [n.data(0,ROLE) for n in self.tree.selectedItems()]
        if self.layout_mode:
            p.notes.clear()
            p.selected = {k for kind,k in keys if kind=="panel"}
            if len(keys)==1 and keys[0][0]=="note":
                p.notes.select(keys[0][1])
                return
            p.sync()
        else:
            p.chosen = {k for kind,k in keys if kind in MOVABLE}
            p.fixed_selection = {pair for pair in keys if pair[0] not in MOVABLE}
            if p.native_mode:
                from native_bundles import expanded
                items = expanded(p.panel.fine.data,[k for kind,k in keys if kind=="native"])
                p.fixed_selection.update(("native",k) for k in items if k in p.marks)
            p.update()

    def arrange(self):
        self.sync()
        p = self.page
        if p is None or p is not self.doc.tabs.currentWidget():
            return
        try:
            mode = self.mode.currentData()
            if self.layout_mode:
                p.change(panels=align(p.item["panels"],p.selected,mode))
            else:
                if len({h[1] for h in p.selected_hits()})<2:
                    raise ValueError("请选中至少两项文字、图例或显著性标注")
                align_graph(p,mode)
            self.note.setProperty("warning",False)
        except ValueError as exc:
            self.note.setProperty("warning",True)
            self.note.setText(str(exc))

    def edit(self):
        self.sync()
        p = self.page
        if p is None or p is not self.doc.tabs.currentWidget():
            return
        if self.layout_mode:
            self.doc.side.widget(0).jump(5 if p.notes.index is not None else 2 if len(p.selected)>1 else 3)
        else:
            keys = {h[1] for h in p.selected_hits()}
            if len(keys)>1:
                from canvas_edit import formatting
                formatting(p,keys)
            elif self.tree.selectedItems():
                hit = self.handles.get(self.tree.selectedItems()[0].data(0,ROLE))
                if hit:
                    p.panel.inspect(hit)
