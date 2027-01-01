"""Transient category previews. The canvas keeps its source image and hit map."""
from PySide6.QtCore import Qt,QRectF,QTimer,QEvent
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import QWidget,QMessageBox
from shape_library import apply_mapping
from native_ui import publish


def regions(canvas,names):
    """Map original category positions through the existing viewport, including zoom."""
    if canvas.external is None:
        if canvas.problem or [g[0] for g in canvas.groups]!=names:
            return {}
        step = (canvas.width()-104)/len(names)
        slots = {name:((80+i*step)/canvas.width(),0,step/canvas.width(),1)
                 for i,name in enumerate(names)}
    else:
        slots = getattr(canvas,"drop_slots",{})
        if set(slots)!=set(names):
            return {}
    return {name:canvas.box(("slot",name,box)) for name,box in slots.items()}


class Ghost(QWidget):
    def __init__(self,canvas):
        super().__init__(canvas)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.canvas = canvas

    def display(self,pix,box,label):
        self.pix,self.box,self.label = pix,box,label
        self.setGeometry(self.canvas.rect())
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        if self.pix:
            p.fillRect(self.rect(),Qt.GlobalColor.white)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            frame = self.canvas.frame()
            size = self.pix.size().scaled(frame.size().toSize(),Qt.AspectRatioMode.KeepAspectRatio)
            area = QRectF(0,0,size.width(),size.height())
            area.moveCenter(frame.center())
            p.drawPixmap(area,self.pix,QRectF(self.pix.rect()))
        if self.box:
            p.setPen(QPen(QColor("#158879"),2,Qt.PenStyle.DashLine))
            p.setBrush(QColor(20,150,130,20))
            p.drawRect(self.box.adjusted(1,1,-1,-1))
        label = p.fontMetrics().elidedText(self.label,Qt.TextElideMode.ElideRight,self.width()-44)
        rect = QRectF(10,10,p.fontMetrics().horizontalAdvance(label)+22,30)
        p.fillRect(rect,QColor("#12675f"))
        p.setPen(Qt.GlobalColor.white)
        p.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
        p.end()


class Drop:
    def __init__(self,worker):
        self.w = worker
        self.d = worker.ui
        self.ghost = Ghost(worker.canvas)
        self.key = self.pending = None
        self.serial = 0
        self.d.tiles.setMouseTracking(True)
        self.d.tiles.itemEntered.connect(self.hover)
        self.d.tiles.viewport().installEventFilter(worker)
        self.w.canvas.destroyed.connect(self.d.reject)

    def clear(self):
        self.serial += 1
        if self.key and self.key!=self.d.key and self.key not in self.d.default_keys:
            self.w.queue.pop(self.key,None)
            self.d.keys.discard(self.key)
            self.w.cache.pop(self.key,None)
        self.key = self.pending = None
        self.ghost.hide()

    def hover(self,item):
        if self.pending or not self.d.docked:
            return
        self.clear()
        key = item.data(Qt.ItemDataRole.UserRole)
        if key in self.d.keys:
            self.key,self.box = key,None
            if key not in self.w.cache and key not in self.w.queue and not (self.w.busy and self.w.busy[0]==key):
                self.w.queue[key] = None
            self.notice = "预览 · "+key[0]+" · 默认映射"
            self.show()

    def show(self):
        if self.key is None:
            return
        cached = self.w.cache.get(self.key)
        if cached:
            self.ghost.display(cached[0],self.box,self.notice)
            if self.pending:
                seq = self.serial
                QTimer.singleShot(0,self.w,lambda:self.confirm(seq))
        elif self.key in self.w.queue or self.w.busy and self.w.busy[0]==self.key:
            self.ghost.display(None,self.box,"正在预览 · "+self.notice)
            self.w.delay.start(70)
        else:
            self.clear()

    def confirm(self,seq):
        if seq!=self.serial or not self.pending:
            return
        d = self.d
        key = self.key
        cached = self.w.cache.get(key)
        if not cached or self.w.current()!=self.w.stamp or not d.isVisible():
            self.clear()
            return
        text = "仅替换「"+key[1][0][0]+"」的图层，使用「"+key[0]+"」第 "+str(int(key[1][0][1])+1)+" 组。"
        ok = QMessageBox.question(d,"应用个人图型",text)==QMessageBox.StandardButton.Yes
        if seq!=self.serial:
            return
        self.clear()
        if ok and self.w.current()==self.w.stamp:
            try:
                publish(d.panel,cached[1])
                d.applied()
            except ValueError as exc:
                d.feedback.setText(str(exc))

    def event(self,target,event):
        t = event.type()
        E = QEvent.Type
        if target is self.d.tiles.viewport():
            if t==E.MouseMove and self.key and self.box is None and not self.d.tiles.itemAt(event.position().toPoint()):
                self.clear()
            if t in (E.Leave,E.MouseButtonPress,E.Wheel) and not self.pending and self.key and self.box is None:
                self.clear()
            return False
        if target is not self.w.canvas:
            return False
        if t==E.DragLeave:
            self.clear()
            return False
        if t not in (E.DragEnter,E.DragMove,E.Drop) or event.source() is not self.d.tiles:
            return False
        d = self.d
        recipe = d.list.currentData()
        if not recipe or self.w.current()!=self.w.stamp or not d.isVisible() or self.pending:
            self.clear()
            event.ignore()
            return True
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if t==E.DragEnter:
            self.clear()
            return True
        boxes = regions(target,d.names)
        name = next((n for n,b in boxes.items() if b.contains(event.position())),None)
        if not name:
            self.clear()
            if not boxes:
                d.feedback.setText("无法定位独立数据组，请使用自定义映射")
            event.ignore()
            return True
        slot = d.drag_slot.currentData()
        key = (d.list.currentText(),((name,slot),))
        if key!=self.key or self.box is None:
            self.clear()
            try:
                fine = apply_mapping(d.panel.fine.data,{name:slot},recipe)
            except ValueError as exc:
                d.feedback.setText(str(exc))
                event.ignore()
                return True
            self.key,self.box = key,boxes[name]
            self.notice = name+" ← "+key[0]+" · "+str(int(slot)+1)
            d.keys.add(key)
            if key not in self.w.cache:
                self.w.queue[key] = fine
            self.show()
        if t==E.Drop:
            self.pending = True
            self.show()
        return True
