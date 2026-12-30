"""Vector editing draft. Accept commits one graph history entry."""
from PySide6.QtCore import Qt,QRectF,QByteArray
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QDialog,QHBoxLayout,QVBoxLayout,QTreeWidget,QTreeWidgetItem,
    QAbstractItemView,QWidget,QFormLayout,QLineEdit,QPushButton,QDialogButtonBox,QLabel,
    QColorDialog,QComboBox,QFileDialog)
from alignment import align,draw_guides
from svg_model import parse,standalone,edit_svg,editable,viewbox


class Preview(QWidget):
    def __init__(self,editor):
        super().__init__()
        self.editor = editor
        self.setMinimumSize(345,255)
        self.svg = QSvgRenderer(self)
        self.boxes = {}
        self.drag = None

    def refresh(self,root):
        if not self.svg.load(QByteArray(standalone(root))):
            raise ValueError("Qt 无法预览此 SVG")
        self.boxes.clear()
        for n in editable(root):
            key = n.get("id")
            if n.tag!="svg" and self.svg.elementExists(key):
                self.boxes[key] = self.svg.transformForElement(key).mapRect(self.svg.boundsOnElement(key))
        self.update()

    def area(self):
        v = self.svg.viewBoxF()
        if v.width()<=0 or v.height()<=0:
            return QRectF(),1
        ratio = min((self.width()-16)/v.width(),(self.height()-16)/v.height())
        w,h = v.width()*ratio,v.height()*ratio
        return QRectF((self.width()-w)/2,(self.height()-h)/2,w,h),ratio

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("#e7ebee"))
        area,scale = self.area()
        p.fillRect(area,QColor("white"))
        self.svg.render(p,area)
        p.translate(area.topLeft())
        p.scale(scale,scale)
        p.translate(-self.svg.viewBoxF().topLeft())
        p.setPen(QPen(QColor("#0789c5"),1.5/scale,Qt.PenStyle.DashLine))
        for key in self.editor.selected():
            if key in self.boxes:
                p.drawRect(self.boxes[key])
        if self.drag:
            _,bounds,delta,lines = self.drag
            p.drawRect(bounds.translated(delta))
            draw_guides(p,self.svg.viewBoxF(),lines,1/scale)
        p.end()

    def mousePressEvent(self,event):
        area,scale = self.area()
        pt = (event.position()-area.topLeft())/scale+self.svg.viewBoxF().topLeft()
        pad = 3/scale
        for key,b in reversed(self.boxes.items()):
            if self.editor.nodes[key].tag!="g" and b.adjusted(-pad,-pad,pad,pad).contains(pt):
                tree = self.editor.tree
                item = self.editor.items[key]
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    item.setSelected(not item.isSelected())
                    return
                if not item.isSelected():
                    parent = item.parent()
                    while parent and not parent.isSelected():
                        parent = parent.parent()
                    if not parent or parent.data(0,Qt.ItemDataRole.UserRole) not in self.boxes:
                        tree.clearSelection()
                        item.setSelected(True)
                tree.scrollToItem(item)
                bounds = QRectF()
                for k in self.editor.selected():
                    if k in self.boxes:
                        bounds = bounds.united(self.boxes[k])
                self.drag = (event.position(),bounds,event.position()*0,(None,None))
                break

    def mouseMoveEvent(self,event):
        if not self.drag:
            return
        start,bounds,_,_ = self.drag
        scale = self.area()[1]
        selected = self.editor.selected()
        exclude = {n.get("id") for k in selected for n in editable(self.editor.nodes[k])}
        others = [b for k,b in self.boxes.items() if k not in exclude and self.editor.nodes[k].tag!="g"]
        delta,lines = align(self,bounds,others,self.svg.viewBoxF(),(event.position()-start)/scale,
                            event.modifiers() & Qt.KeyboardModifier.AltModifier,5/scale)
        self.drag = start,bounds,delta,lines
        self.update()

    def mouseReleaseEvent(self,event):
        if not self.drag:
            return
        self.mouseMoveEvent(event)
        start,_,delta,_ = self.drag
        self.drag = None
        self.update()
        if (event.position()-start).manhattanLength()<3:
            return
        ids = self.editor.selected()
        if any(k not in self.boxes for k in ids):
            return
        transforms = [self.svg.transformForElement(k) for k in ids]
        inverse,ok = transforms[0].inverted()
        if not ok or any(t!=transforms[0] for t in transforms):
            self.editor.info.setText("请在同一坐标系内拖动")
            return
        local = inverse.map(delta)-inverse.map(delta*0)
        self.editor.action("set",transform=f"translate({local.x():.6f} {local.y():.6f})")


class VectorEditor(QDialog):
    def __init__(self,parent,layer,standalone_mode=False):
        super().__init__(parent)
        self.layer = layer
        self.standalone_mode = standalone_mode
        self.history = []
        self.future = []
        self.setWindowTitle("SVG · 矢量图层")
        self.resize(1110,660)
        main = QVBoxLayout(self)
        row = QHBoxLayout()
        main.addLayout(row,1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["元素 / ID","文字"])
        self.tree.setColumnWidth(0,158)
        self.tree.setMaximumWidth(305)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        row.addWidget(self.tree)
        self.preview = Preview(self)
        row.addWidget(self.preview,1)
        form = QFormLayout()
        row.addLayout(form)
        self.inputs = {}
        self.form = form
        for key,label in [("fill","填充"),("stroke","描边"),("stroke-width","线宽"),("opacity","不透明度 0–1"),
                          ("text","文字"),("font-family","字体"),("font-size","字号"),("dx","水平移动"),
                          ("dy","垂直移动"),("angle","旋转 °"),("scale","缩放倍数"),
                          ("width","矩形宽度"),("height","矩形高度"),("r","圆半径")]:
            field = QLineEdit()
            field.setMaximumWidth(148)
            self.inputs[key] = field
            if key in ("fill","stroke"):
                field.setPlaceholderText("#RRGGBB / none")
                line = QHBoxLayout()
                line.addWidget(field)
                color = QPushButton("…")
                color.setFixedWidth(32)
                color.clicked.connect(lambda _,f=field:self.color(f))
                line.addWidget(color)
                form.addRow(label,line)
            else:
                form.addRow(label,field)
        self.visible = QComboBox()
        self.visible.addItems(["保持","显示","隐藏"])
        form.addRow("可见性",self.visible)
        apply = QPushButton("应用到选中元素")
        apply.clicked.connect(self.apply_fields)
        form.addRow(apply)
        buttons = QHBoxLayout()
        main.addLayout(buttons)
        for title,key in [("成组","group"),("拆组","ungroup"),("上移一层","raise"),("下移一层","lower"),
                          ("撤销","undo"),("重做","redo"),("导出 SVG…","export")]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False,k=key:self.action(k))
            buttons.addWidget(button)
        self.info = QLabel("点选图元或在树中多选。留空保持原值，位移使用 SVG 坐标。")
        main.addWidget(self.info)
        ok = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        if standalone_mode:
            ok.button(QDialogButtonBox.StandardButton.Ok).setText("另存 SVG…")
        ok.accepted.connect(self.finish)
        ok.rejected.connect(self.reject)
        main.addWidget(ok)
        self.tree.itemSelectionChanged.connect(self.selection)
        self.refresh()

    def color(self,field):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            field.setText(color.name())

    def selected(self):
        return [i.data(0,Qt.ItemDataRole.UserRole) for i in self.tree.selectedItems()]

    def selection(self):
        self.preview.update()
        for key,f in self.inputs.items():
            f.clear()
            f.setPlaceholderText("")
        self.visible.setCurrentIndex(0)
        selected = self.selected()
        kinds = {self.nodes[k].tag for k in selected}
        for key in ("width","height","r"):
            self.form.setRowVisible(self.inputs[key],kinds==({"circle"} if key=="r" else {"rect"}))
        if len(selected)==1:
            n = self.nodes[selected[0]]
            for key,f in self.inputs.items():
                f.setPlaceholderText(n.text or "" if key=="text" else n.get(key,""))
        self.info.setText(f"已选 {len(selected)} 个元素 · Ctrl 多选 · 留空保留 · 旋转和缩放以画布中心为基准")

    def refresh(self,selected=()):
        self.root = parse(self.layer["svg"])
        self.preview.refresh(self.root)
        self.items,self.nodes = {},{}
        selected = set(selected)
        self.tree.blockSignals(True)
        self.tree.clear()
        def add(n,parent):
            key = n.get("id")
            item = QTreeWidgetItem(parent,[n.tag+" · "+key,(n.text or "")[:50]])
            item.setData(0,Qt.ItemDataRole.UserRole,key)
            self.items[key],self.nodes[key] = item,n
            item.setSelected(key in selected)
            for child in n:
                if child.tag not in ("defs","clipPath"):
                    add(child,item)
        add(self.root,self.tree)
        self.tree.expandToDepth(1)
        self.tree.blockSignals(False)
        for k in selected:
            if k in self.items:
                self.tree.scrollToItem(self.items[k])
                break
        self.selection()

    def action(self,op,**changes):
        ids = self.selected()
        try:
            if op=="export":
                if not self.apply_fields():
                    return False
                path,_ = QFileDialog.getSaveFileName(self,"另存独立图层","layer.svg","SVG (*.svg)")
                if not path:
                    return False
                with open(path,"xb") as f:
                    f.write(standalone(self.root))
                return True
            if op in ("undo","redo"):
                src,dst = (self.history,self.future) if op=="undo" else (self.future,self.history)
                if not src:
                    return False
                dst.append(self.layer)
                self.layer = src.pop()
            else:
                new = edit_svg(self.layer,ids,op,**changes)
                self.history = (self.history+[self.layer])[-20:]
                self.future.clear()
                self.layer = new
            self.refresh(ids)
            return True
        except (ValueError,OSError) as exc:
            self.info.setText(str(exc))
            return False

    def apply_fields(self):
        values = {k:f.text() for k,f in self.inputs.items() if f.text()}
        if self.visible.currentIndex():
            values["visible"] = self.visible.currentIndex()==1
        if not values:
            return True
        if {"dx","dy","angle","scale"}&values.keys():
            x,y,w,h = viewbox(self.root)
            cx,cy = x+w/2,y+h/2
            dx,dy = values.pop("dx","0"),values.pop("dy","0")
            angle,scale = values.pop("angle","0"),values.pop("scale","1")
            values["transform"] = (f"translate({dx} {dy}) translate({cx} {cy}) rotate({angle}) "
                                   f"scale({scale}) translate({-cx} {-cy})")
        return self.action("set",**values)

    def finish(self):
        if self.apply_fields() and (not self.standalone_mode or self.action("export")):
            self.accept()


def open_vector(host):
    from hybrid import import_layer
    from PySide6.QtWidgets import QMessageBox
    path,_ = QFileDialog.getOpenFileName(host,"编辑独立 SVG 副本","","SVG (*.svg)")
    if path:
        try:
            editor = VectorEditor(host,import_layer(path),standalone_mode=True)
            editor.exec()
            editor.deleteLater()
        except (OSError,ValueError) as exc:
            QMessageBox.warning(host,"无法打开 SVG",str(exc))
