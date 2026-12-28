"""Project graph references on a millimetre page."""
from copy import deepcopy
from PySide6.QtCore import Qt,QObject,QEvent,QMimeData,QRectF,QPointF
from PySide6.QtGui import QDrag,QColor,QPainter,QPen
from PySide6.QtWidgets import (QWidget,QApplication,QPushButton,QComboBox,QLabel,
                               QFormLayout,QHBoxLayout,QDoubleSpinBox)
from layout_model import add_panel,grid_panels

MIME = "application/x-figure-studio-graph"
LEFT = Qt.MouseButton.LeftButton
CENTER = Qt.AlignmentFlag.AlignCenter


class GraphDrag(QObject):
    """Defer tree navigation until release when dragging onto the active Layout."""
    def __init__(self,host):
        super().__init__(host)
        self.host = host
        self.press = None
        host.objects.viewport().installEventFilter(self)

    def eventFilter(self,view,event):
        kind = event.type()
        if kind not in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease,QEvent.Type.MouseMove):
            return False
        doc = getattr(self.host,"active",None)
        if not doc or not isinstance(doc.tabs.currentWidget(),LayoutPage):
            self.press = None
            return False
        pos = event.position().toPoint()
        if kind==QEvent.Type.MouseButtonPress and event.button()==LEFT:
            node = self.host.objects.itemAt(pos)
            index = node.data(0,Qt.ItemDataRole.UserRole) if node else None
            if index is not None:
                uid = list(doc.pages)[index]
                if doc.book.items[uid]["kind"]=="graph":
                    self.press = pos,uid
                    return True
        if not self.press:
            return False
        start,uid = self.press
        if kind==QEvent.Type.MouseButtonRelease:
            self.press = None
            doc.tabs.setCurrentWidget(doc.pages[uid])
        elif (pos-start).manhattanLength()>=QApplication.startDragDistance():
            self.press = None
            drag = QDrag(self.host.objects)
            data = QMimeData()
            data.setData(MIME,uid.encode())
            drag.setMimeData(data)
            drag.exec(Qt.DropAction.CopyAction)
        return True


class LayoutPage(QWidget):
    def __init__(self,doc,uid):
        super().__init__()
        self.doc,self.uid = doc,uid
        self.selected = set()
        self.drag = None
        self.undo_stack,self.redo_stack = [],[]
        self.images = {}
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(340,280)

    @property
    def item(self):
        return self.doc.book.items[self.uid]

    def invalidate(self):
        self.images.clear()
        self.update()

    def frame(self):
        w,h = self.item["width"],self.item["height"]
        scale = min((self.width()-36)/w,(self.height()-36)/h)
        return QRectF((self.width()-w*scale)/2,(self.height()-h*scale)/2,w*scale,h*scale),scale

    def rect_for(self,p):
        f,s = self.frame()
        return QRectF(f.x()+p["x"]*s,f.y()+p["y"]*s,p["w"]*s,p["h"]*s)

    def sync(self):
        self.selected.intersection_update(range(len(self.item["panels"])))
        self.doc.layout_tools.bind(self)
        self.update()

    def change(self,**fields):
        old = self.item
        if all(old[k]==v for k,v in fields.items()):
            return
        self.doc.book.change(self.uid,**fields)
        self.undo_stack.append({k:old[k] for k in fields})
        self.undo_stack = self.undo_stack[-50:]
        self.redo_stack.clear()
        self.doc.mark()
        self.sync()

    def travel(self,redo=False):
        src,dst = (self.redo_stack,self.undo_stack) if redo else (self.undo_stack,self.redo_stack)
        if not src:
            return
        fields = src[-1]
        old = self.item
        self.doc.book.change(self.uid,**fields)
        dst.append({k:old[k] for k in fields})
        src.pop()
        self.doc.mark()
        self.selected.clear()
        self.sync()

    def add(self,uid,x=None,y=None):
        panels = add_panel(self.item,uid,x,y)
        self.selected = {len(panels)-1}
        self.change(panels=panels)

    def remove(self):
        if self.selected:
            panels = [p for i,p in enumerate(self.item["panels"]) if i not in self.selected]
            self.selected.clear()
            self.change(panels=panels)

    def graph_id(self,event):
        uid = bytes(event.mimeData().data(MIME)).decode("ascii","ignore")
        if self.doc.book.items.get(uid,{}).get("kind")=="graph" and self.doc.tabs.currentWidget() is self:
            return uid

    def dragEnterEvent(self,event):
        if self.graph_id(event):
            event.acceptProposedAction()

    def dropEvent(self,event):
        uid = self.graph_id(event)
        f,s = self.frame()
        if uid and f.contains(event.position()):
            pos = (event.position()-f.topLeft())/s
            self.doc.layout_tools.safe(lambda:self.add(uid,pos.x(),pos.y()))
            event.acceptProposedAction()

    def hit(self,pos):
        return next((i for i,p in reversed(list(enumerate(self.item["panels"])))
                     if self.rect_for(p).contains(pos)),None)

    def mouseDoubleClickEvent(self,event):
        i = self.hit(event.position())
        self.drag = None
        if i is not None:
            self.doc.tabs.setCurrentWidget(self.doc.pages[self.item["panels"][i]["graph"]])

    def mousePressEvent(self,event):
        if event.button()!=LEFT:
            return
        self.setFocus()
        i = self.hit(event.position())
        if i is None:
            self.selected.clear()
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.selected.symmetric_difference_update({i})
        else:
            self.selected = {i}
            p = self.item["panels"][i]
            resize = (self.rect_for(p).bottomRight()-event.position()).manhattanLength()<18
            self.drag = i,event.position(),resize,p.copy()
        self.sync()

    def mouseMoveEvent(self,event):
        if not self.drag:
            return
        i,start,resize,p = self.drag
        item = self.item
        original = item["panels"][i]
        delta = (event.position()-start)/self.frame()[1]
        if resize:
            p["w"] = min(item["width"]-p["x"],max(30,original["w"]+delta.x()))
            p["h"] = min(item["height"]-p["y"],max(25,original["h"]+delta.y()))
        else:
            p["x"] = max(0,min(item["width"]-p["w"],original["x"]+delta.x()))
            p["y"] = max(0,min(item["height"]-p["h"],original["y"]+delta.y()))
        self.update()

    def mouseReleaseEvent(self,event):
        if self.drag:
            self.mouseMoveEvent(event)
            i,_,_,p = self.drag
            self.drag = None
            panels = self.item["panels"].copy()
            panels[i] = p
            self.doc.layout_tools.safe(lambda:self.change(panels=panels))
            self.update()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.drag = None
            self.update()
        elif event.key()==Qt.Key.Key_Delete:
            self.remove()
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() in (Qt.Key.Key_Z,Qt.Key.Key_Y):
            self.doc.layout_tools.safe(lambda:self.travel(event.key()==Qt.Key.Key_Y))
        else:
            super().keyPressEvent(event)

    def image(self,uid):
        page = self.doc.pages[uid]
        obj = self.doc.book.items[uid]
        report = self.doc.pages[obj["source"]]
        if "plan" in self.doc.book.items[obj["source"]]:
            if not report.snapshot:
                return None
            return page.external
        if page.external is not None:
            return page.external
        if page.problem:
            return None
        if uid not in self.images:
            self.images[uid] = page.grab()
        return self.images[uid]

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),QColor("#e7edef"))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame,scale = self.frame()
        painter.fillRect(frame,QColor("white"))
        painter.setPen(QColor("#4f6979"))
        if not self.item["panels"]:
            painter.drawText(frame,CENTER,"从项目侧栏 Graphs 拖入图形\n或在右侧选择已有图形")
        for i,panel in enumerate(self.item["panels"]):
            if self.drag and i==self.drag[0]:
                panel = self.drag[3]
            box = self.rect_for(panel)
            uid = panel["graph"]
            pix = self.image(uid)
            painter.fillRect(box,QColor("white"))
            if pix is not None and not pix.isNull():
                factor = min(box.width()/pix.width(),box.height()/pix.height())
                target = QRectF(0,0,pix.width()*factor,pix.height()*factor)
                target.moveCenter(box.center())
                painter.drawPixmap(target,pix,QRectF(pix.rect()))
            else:
                painter.setPen(QColor("#a34928"))
                painter.drawText(box,CENTER|Qt.TextFlag.TextWordWrap,
                                 self.doc.book.items[uid]["name"]+"\n请检查源图或重新分析")
            active = i in self.selected
            painter.setPen(QPen(QColor("#087f76" if active else "#d7dfe3"),2 if active else 1))
            painter.drawRect(box)
            if active:
                painter.fillRect(QRectF(box.right()-7,box.bottom()-7,8,8),QColor("#087f76"))
        painter.end()


class LayoutTools(QWidget):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.page = None
        self.busy = False
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.info = QLabel()
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        form.addRow(self.info)
        self.graphs = QComboBox()
        self.graphs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.graphs.setMinimumContentsLength(8)
        form.addRow("Graphs",self.graphs)
        self.buttons(form,[("加入分图",self.add_current),("移除选中",lambda:self.page.remove())])
        self.buttons(form,[("撤销",lambda:self.page.travel()),("重做",lambda:self.page.travel(True))])
        self.coords = {}
        for k,name in zip(("x","y","w","h"),("左","上","宽","高")):
            spin = QDoubleSpinBox()
            spin.setRange(0,360)
            spin.setSuffix(" mm")
            spin.setKeyboardTracking(False)
            self.coords[k] = spin
            form.addRow(name,spin)
        self.buttons(form,[("应用位置与尺寸",self.position)])
        self.hide()

    def buttons(self,form,items):
        row = QHBoxLayout()
        for text,callback in items:
            btn = QPushButton(text)
            btn.clicked.connect(lambda _,fn=callback:self.safe(fn))
            row.addWidget(btn)
        form.addRow(row)

    def safe(self,fn):
        try:
            fn()
        except (ValueError,OSError) as exc:
            self.info.setText(str(exc))

    def add_current(self):
        if self.graphs.currentData():
            self.safe(lambda:self.page.add(self.graphs.currentData()))

    def position(self):
        if len(self.page.selected)==1:
            panels = deepcopy(self.page.item["panels"])
            panels[next(iter(self.page.selected))].update({k:w.value() for k,w in self.coords.items()})
            self.page.change(panels=panels)

    def bind(self,page):
        self.page = page
        prior = self.graphs.currentData()
        self.graphs.clear()
        for uid,obj in self.doc.book.items.items():
            if obj["kind"]=="graph":
                self.graphs.addItem(obj["name"],uid)
        self.graphs.setCurrentIndex(max(0,self.graphs.findData(prior)))
        n = len(page.item["panels"])
        panel = page.item["panels"][next(iter(page.selected))] if len(page.selected)==1 else None
        for key,spin in self.coords.items():
            spin.setEnabled(bool(panel))
            spin.setValue(panel[key] if panel else 0)
        source = self.doc.book.items[panel["graph"]]["name"] if panel else "双击分图打开来源"
        self.info.setText(f"{n} 张分图 · {source}")
