"""Selection-aware inspector actions. Never change focus or interrupt a drag."""
from PySide6.QtCore import Qt,QTimer,QEvent
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QLabel,QToolButton,QPushButton,
                               QApplication,QMenu,QSizePolicy)
from canvas_view import MOVABLE


def selection(doc,page,kind):
    if kind=="layout":
        if page.notes.index is not None:
            return (("note",page.notes.index),)
        return tuple(("panel",i) for i in sorted(page.selected))
    if kind!="graph" or not doc.graph_panel.isEnabled():
        return ()
    keys = {(h[0],h[1]) for h in page.selected_hits()}
    keys.update(page.fixed_selection)
    return tuple(sorted(keys))


def destination(keys):
    kind,key = keys[0]
    if kind=="panel":
        return 3 if len(keys)==1 else 0
    if kind=="note":
        return 5
    if len(keys)>1 and all(k in MOVABLE for k,_ in keys):
        return 5
    if kind=="native":
        return 3 if key.startswith(("sig:","comparison:")) else "layers"
    return {"axis":0,"group":1,"error":2,"sig":3,"point":4,"text":5,"legend":5,
            "title":"base","hybrid":"hybrid"}.get(kind,"base")


class SelectionBar(QWidget):
    def __init__(self,inspector):
        super().__init__(inspector.head)
        self.nav = inspector
        self.doc = inspector.doc
        self.signature = None
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0,0,0,0)
        self.row.setSpacing(3)
        self.name = QLabel()
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.name.setStyleSheet("font-weight:600;color:#115f55")
        self.row.addWidget(self.name,1)
        self.follow = QToolButton()
        self.follow.setText("跟随")
        self.follow.setCheckable(True)
        self.follow.setChecked(True)
        self.follow.setToolTip("随画布选区定位属性，关闭后保留当前分区")
        self.follow.clicked.connect(lambda *_:self.sync(True))
        self.row.addWidget(self.follow)
        self.quick = QPushButton()
        self.quick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.quick.clicked.connect(lambda:self.menu.actions()[1].trigger() if len(self.menu.actions())>1 else None)
        self.row.addWidget(self.quick)
        self.menu = QMenu(self)
        self.more = QToolButton()
        self.more.setText("操作")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setMenu(self.menu)
        self.row.addWidget(self.more)
        self.hide()
        self.timer = QTimer(self,interval=100)
        self.timer.timeout.connect(self.sync)

    def eventFilter(self,page,event):
        if event.type() in (QEvent.Type.MouseButtonRelease,QEvent.Type.KeyRelease):
            QTimer.singleShot(0,self,self.sync)
        return False

    def sync(self,force=False):
        doc,nav = self.doc,self.nav
        if not nav.isVisible() or QApplication.mouseButtons() or self.menu.isVisible():
            return
        page = doc.tabs.currentWidget()
        kind = getattr(nav,"kind","")
        if page is None or kind not in ("graph","layout") or doc.pages.get(nav.uid) is not page:
            return
        if any(getattr(page,k,None) for k in ("mark_drag","drag","svg_drag","editor","marquee")):
            return
        keys = selection(doc,page,kind)
        signature = (page,keys)
        if signature==self.signature and not force:
            return
        self.signature = signature
        self.setVisible(bool(keys))
        self.menu.clear()
        if not keys:
            nav.arrange()
            return
        graph = doc.graph_panel
        k,key = keys[0]
        target = destination(keys)
        if target not in nav.buttons:
            target = 5 if 5 in nav.buttons else "base"
        names = dict(axis="坐标轴",group="分组",point="数据点",error="误差线",text="文字",
                     sig="显著性",title="标题",legend="图例",native="图层",hybrid="叠加层",
                     panel="分图",note="标注")
        label = names.get(k,k)+" · "+str(key+1 if isinstance(key,int) else key)
        if len(keys)>1:
            label = f"已选 {len(keys)} 项"
        self.name.setText(label)
        self.name.setToolTip("\n".join(f"{names.get(a,a)} · {b}" for a,b in keys))
        def add(title,fn):
            def run():
                if (doc.tabs.currentWidget() is page and doc.pages.get(nav.uid) is page
                        and selection(doc,page,kind)==keys):
                    try:
                        fn()
                    except (ValueError,IndexError) as exc:
                        doc.tabs.window().statusBar().showMessage(str(exc),4000)
            self.menu.addAction(title,run)
        add("定位属性",lambda:nav.jump(target))
        if kind=="layout":
            if k=="panel":
                if len(keys)==1:
                    add("打开源图",lambda:doc.tabs.setCurrentWidget(doc.pages[page.item["panels"][key]["graph"]]))
                else:
                    add("对齐与分布",lambda:nav.jump(0))
                add("统一样式",lambda:nav.jump(2))
                for axis in ("x","y"):
                    add("联动 "+axis.upper()+" 轴",lambda a=axis:doc.layout_tools.safe(lambda:doc.layout_tools.edit_axis(a)))
        elif all(a in MOVABLE for a,_ in keys):
            from canvas_edit import formatting,apply_labels
            selected = {b for _,b in keys}
            add("文字格式",lambda:formatting(page,selected))
            add("加粗",lambda:apply_labels(page,selected,{"bold":True}))
            if len(keys)>1:
                from layer_tree import align_graph
                for mode,title in (("left","左对齐"),("top","顶部对齐")):
                    add(title,lambda m=mode:align_graph(page,m))
        elif all(a=="native" for a,_ in keys):
            if len(keys)==1:
                add("编辑此图层",lambda:graph.inspect(("native",key,[],"")))
            add("编组与锁定",doc.layer_tree.manage_bundles)
            add("副本与顺序",doc.layer_tree.organize)
        elif k=="hybrid":
            add("编辑图层",lambda:graph.inspect(("hybrid",key,[],"")))
        elif k=="axis":
            add("切换网格",graph.grid.click)
        elif k in ("group","point","error"):
            for section in (1,2,4,"layers"):
                if section in nav.buttons:
                    add(nav.buttons[section].text(),lambda s=section:nav.jump(s))
        self.quick.setVisible(len(self.menu.actions())>1)
        if len(self.menu.actions())>1:
            self.quick.setText(self.menu.actions()[1].text())
        nav.arrange()
        if not self.follow.isChecked():
            return
        if kind=="graph":
            fine = graph.fine
            group = key.partition(":")[2] if k=="native" else key
            if k in ("native","point","group") and len(keys)==1:
                for combo in (fine.group,fine.symbols.scope,graph.layers.scope):
                    index = combo.findText(group) if combo is fine.group else combo.findData(group)
                    if index>=0:
                        combo.setCurrentIndex(index)
            if k=="axis" and fine.axis.findData(key)>=0:
                fine.axis.setCurrentIndex(fine.axis.findData(key))
            if k in MOVABLE:
                fine.positions.bind(page,key)
        focus = QApplication.focusWidget()
        in_tree = focus and (focus is doc.layer_tree.tree or doc.layer_tree.tree.isAncestorOf(focus))
        nav.jump(target,automatic=True,scroll=not in_tree)
