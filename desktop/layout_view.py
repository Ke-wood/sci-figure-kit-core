"""Project graph references on a millimetre page."""
from copy import deepcopy
from PySide6.QtCore import Qt,QObject,QEvent,QMimeData,QRectF,QPointF
from PySide6.QtGui import QDrag,QColor,QPainter,QPen
from PySide6.QtWidgets import (QWidget,QApplication,QPushButton,QComboBox,QLabel,
                               QFormLayout,QHBoxLayout,QDoubleSpinBox)
from layout_model import add_panel,grid_panels
from layout_job import LayoutJob
from layout_geometry import snap
from alignment import preferences
from layout_tools import PageSettings
from canvas_navigation import Viewport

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
            uid = node.data(0,Qt.ItemDataRole.UserRole) if node else None
            if uid in doc.pages:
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
        from note_tools import Notes
        self.notes = Notes(self)
        self.job = LayoutJob(self)
        self.viewport_state = Viewport(self,layout=True)
        self.guides = (None,None)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(340,280)

    @property
    def item(self):
        return self.doc.book.items[self.uid]

    def showEvent(self,event):
        super().showEvent(event)
        self.job.delay.start(120)

    def invalidate(self):
        self.job.invalidate()
        self.images.clear()
        self.update()

    def frame(self):
        frame = self.viewport_state.frame()
        return frame,frame.width()/self.item["width"]

    def rect_for(self,p):
        f,s = self.frame()
        return QRectF(f.x()+p["x"]*s,f.y()+p["y"]*s,p["w"]*s,p["h"]*s)

    def sync(self):
        from direct_edit import dismiss
        dismiss(self)
        self.selected.intersection_update(range(len(self.item["panels"])))
        self.doc.layout_tools.bind(self)
        self.update()

    def change(self,**fields):
        old = self.item
        if "panels" in fields and "annotations" not in fields and old.get("annotations"):
            from layout_notes import attach
            keep = {p["graph"] for p in fields["panels"]}
            notes = [attach(old,n,None) if "anchor" in n and n["anchor"] not in keep else n
                     for n in old["annotations"]]
            if notes!=old["annotations"]:
                fields["annotations"] = notes
        if "panels" in fields and "uniform" not in fields:
            from page_axes import prune
            updated = prune(old["uniform"],{p["graph"] for p in fields["panels"]})
            if updated!=old["uniform"]:
                fields["uniform"] = updated
        if all(old.get(k,[])==v for k,v in fields.items()):
            return
        self.doc.book.change(self.uid,**fields)
        self.undo_stack.append({k:old.get(k,[]) for k in fields})
        self.undo_stack = self.undo_stack[-50:]
        self.redo_stack.clear()
        self.refresh_changes(fields)

    def refresh_changes(self,fields):
        self.notes.clear()
        if set(fields)!={"annotations"} or self.job.exporting:
            self.invalidate()
        elif self.job.images:
            self.job.summary()
        self.doc.mark()
        self.sync()

    def travel(self,redo=False):
        src,dst = (self.redo_stack,self.undo_stack) if redo else (self.undo_stack,self.redo_stack)
        if not src:
            return
        fields = src[-1]
        old = self.item
        self.doc.book.change(self.uid,**fields)
        dst.append({k:old.get(k,[]) for k in fields})
        src.pop()
        self.selected.clear()
        self.refresh_changes(fields)

    def add(self,uid,x=None,y=None):
        self.notes.clear()
        panels = add_panel(self.item,uid,x,y)
        self.selected = {len(panels)-1}
        self.change(panels=panels)

    def remove(self):
        if self.notes.index is not None:
            return self.notes.remove()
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

    @staticmethod
    def overlaps(first,second):
        return (
            min(first["x"]+first["w"],second["x"]+second["w"])-max(first["x"],second["x"])>1e-9
            and min(first["y"]+first["h"],second["y"]+second["h"])-max(first["y"],second["y"])>1e-9
        )

    def drag_preview(self,i):
        if not self.drag:
            return None
        anchor,_,_,panel = self.drag
        if isinstance(panel,list):
            return next((preview for index,_,preview in panel if index==i),None)
        return panel if i==anchor else None

    def move_group(self,event):
        _,start,_,panels = self.drag
        item = self.item
        delta = (event.position()-start)/self.frame()[1]
        left = min(panel["x"] for _,panel,_ in panels)
        right = max(panel["x"]+panel["w"] for _,panel,_ in panels)
        top = min(panel["y"] for _,panel,_ in panels)
        bottom = max(panel["y"]+panel["h"] for _,panel,_ in panels)
        dx = max(-left,min(item["width"]-right,delta.x()))
        dy = max(-top,min(item["height"]-bottom,delta.y()))
        indices = {index for index,_,_ in panels}
        self.guides = (None,None)
        if not event.modifiers() & Qt.KeyboardModifier.AltModifier and delta.manhattanLength()>0:
            block = dict(x=left+dx,y=top+dy,w=right-left,h=bottom-top)
            others = [p for i,p in enumerate(item["panels"]) if i not in indices]
            result,x,y = snap(block,others,item["width"],item["height"],5/self.frame()[1])
            guides,magnet = preferences(self)
            if magnet:
                dx,dy = result["x"]-left,result["y"]-top
            if guides:
                self.guides = x,y
        candidates = {}
        for index,panel,_ in panels:
            candidate = dict(panel,x=panel["x"]+dx,y=panel["y"]+dy)
            if any(
                not self.overlaps(panel,other)
                and self.overlaps(candidate,other)
                for n,other in enumerate(item["panels"]) if n not in indices
            ):
                self.update()
                return
            candidates[index] = candidate
        for index,_,preview in panels:
            preview.update(x=candidates[index]["x"],y=candidates[index]["y"])
        self.update()

    def mouseDoubleClickEvent(self,event):
        if self.notes.index is not None or self.notes.pending:
            return
        i = self.hit(event.position())
        self.drag = None
        if i is not None:
            for (idx,axis),rect in getattr(self,"axis_boxes",{}).items():
                if idx==i and rect.contains(event.position()):
                    if i not in self.selected:
                        self.selected = {i}
                    tools = self.doc.layout_tools
                    tools.safe(lambda:tools.edit_axis(axis))
                    return
            self.doc.tabs.setCurrentWidget(self.doc.pages[self.item["panels"][i]["graph"]])

    def mousePressEvent(self,event):
        if event.button()!=LEFT:
            return
        self.setFocus()
        from direct_edit import dismiss
        dismiss(self)
        self.click_pos = event.position()
        if self.notes.press(event):
            return
        i = self.hit(event.position())
        if i is None:
            from layer_tree import start
            start(self,event)
            if not self.marquee[1]:
                self.selected.clear()
            self.drag = None
            self.guides = (None,None)
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.drag = None
            self.guides = (None,None)
            self.selected.symmetric_difference_update({i})
        else:
            group = i in self.selected and len(self.selected)>1
            if not group:
                self.selected = {i}
            p = self.item["panels"][i]
            resize = not group and (self.rect_for(p).bottomRight()-event.position()).manhattanLength()<18
            self.guides = (None,None)
            preview = ([(n,self.item["panels"][n].copy(),self.item["panels"][n].copy())
                        for n in sorted(self.selected)]
                       if group else p.copy())
            self.drag = i,event.position(),resize,preview
        self.sync()

    def mouseMoveEvent(self,event):
        from layer_tree import sweep
        if sweep(self,event):
            return
        if self.notes.start is not None:
            return self.notes.move(event)
        if not self.drag:
            return
        if isinstance(self.drag[3],list):
            return self.move_group(event)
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
            self.guides = (None,None)
            if not event.modifiers() & Qt.KeyboardModifier.AltModifier and delta.manhattanLength()>0:
                others = [other for n,other in enumerate(item["panels"]) if n!=i]
                result,x,y = snap(p,others,item["width"],item["height"],5/self.frame()[1])
                guides,magnet = preferences(self)
                if magnet:
                    p.update(result)
                if guides:
                    self.guides = x,y
        self.update()

    def mouseReleaseEvent(self,event):
        from layer_tree import sweep
        if sweep(self,event,True):
            return
        pos = getattr(self,"click_pos",None)
        self.click_pos = None
        if self.notes.start is not None:
            return self.doc.layout_tools.safe(lambda:self.notes.release(event))
        if self.drag and pos is not None and (pos-event.position()).manhattanLength()<4:
            self.drag = None
            self.guides = (None,None)
            self.update()
        if self.drag:
            self.mouseMoveEvent(event)
            i,_,_,preview = self.drag
            self.drag = None
            panels = self.item["panels"].copy()
            if isinstance(preview,list):
                for index,_,candidate in preview:
                    panels[index] = candidate
            else:
                panels[i] = preview
            self.doc.layout_tools.safe(lambda:self.change(panels=panels))
            self.update()
        if pos is not None and (pos-event.position()).manhattanLength()<4 and self.selected:
            from direct_edit import layout
            layout(self,event.position())

    def keyPressEvent(self,event):
        from direct_edit import dismiss,nudge
        if nudge(self,event):
            return
        if event.key()==Qt.Key.Key_Escape:
            self.click_pos = None
            dismiss(self)
            self.notes.clear()
            self.drag = None
            self.selected.clear()
            self.sync()
            self.update()
        elif event.key()==Qt.Key.Key_Delete:
            self.doc.layout_tools.safe(self.remove)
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
        self.axis_boxes = {}
        for i,panel in enumerate(self.item["panels"]):
            preview = self.drag_preview(i)
            if preview is not None:
                panel = preview
            box = self.rect_for(panel)
            uid = panel["graph"]
            if self.item["labels"]:
                font = painter.font()
                font.setFamily(self.item["uniform"].get("family","DejaVu Sans"))
                font.setPixelSize(max(6,round(12*scale*25.4/72)))
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(QColor("#101419"))
                painter.drawText(box,Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop,chr(65+i))
                box = box.adjusted(0,6*scale,0,0)
            from page_style import panel_height
            box.setHeight(box.height()-(panel["h"]-panel_height(self.item,panel))*scale)
            pix = self.job.images[i] if i<len(self.job.images) else self.job.partial.get(i)
            if pix is None:
                pix = self.image(uid)
            painter.fillRect(box,QColor("white"))
            if pix is not None and not pix.isNull():
                factor = min(box.width()/pix.width(),box.height()/pix.height())
                target = QRectF(0,0,pix.width()*factor,pix.height()*factor)
                target.moveCenter(box.center())
                painter.drawPixmap(target,pix,QRectF(pix.rect()))
                if self.job.images and i<len(getattr(self.job,"axes",[])):
                    data = self.job.axes[i]
                    x,y,w,h = data["bounds"]
                    left,bottom = target.left()+x*target.width(),target.bottom()-y*target.height()
                    if "y" in data["limits"]:
                        self.axis_boxes[i,"y"] = QRectF(left-26,bottom-h*target.height(),32,h*target.height())
                    if "x" in data["limits"]:
                        self.axis_boxes[i,"x"] = QRectF(left,bottom-5,w*target.width(),26)
            else:
                painter.setPen(QColor("#a34928"))
                painter.drawText(box,CENTER|Qt.TextFlag.TextWordWrap,
                                 self.doc.book.items[uid]["name"]+"\n请检查源图或重新分析")
            box = self.rect_for(panel)
            active = i in self.selected
            painter.setPen(QPen(QColor("#087f76" if active else "#d7dfe3"),2 if active else 1))
            painter.drawRect(box)
            if active:
                painter.fillRect(QRectF(box.right()-7,box.bottom()-7,8,8),QColor("#087f76"))
        if self.job.legend is not None:
            painter.drawPixmap(frame,self.job.legend,QRectF(self.job.legend.rect()))
        self.notes.draw(painter)
        if self.drag:
            x,y = self.guides
            painter.setPen(QPen(QColor("#d85375"),1,Qt.PenStyle.DashLine))
            if x is not None:
                left = frame.left()+x*scale
                painter.drawLine(QPointF(left,frame.top()),QPointF(left,frame.bottom()))
            if y is not None:
                top = frame.top()+y*scale
                painter.drawLine(QPointF(frame.left(),top),QPointF(frame.right(),top))
        painter.end()


class LayoutTools(QWidget,PageSettings):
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
        self.buttons(form,[("加入并按列重排",self.add_grid)])
        self.buttons(form,[("撤销",lambda:self.page.travel()),("重做",lambda:self.page.travel(True))])
        outer = form
        form = self.sections(outer)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(44)
        outer.addRow(self.status)
        self.buttons(outer,[("查看投稿检查",lambda:self.page.job.proof())])
        self.buttons(outer,[("整页导出 · PDF / SVG / PNG",lambda:self.page.job.choose())])
        self.coords = {}
        for k,name in zip(("x","y","w","h"),("左","上","宽","高")):
            spin = QDoubleSpinBox()
            spin.setRange(0,360)
            spin.setSuffix(" mm")
            spin.setKeyboardTracking(False)
            self.coords[k] = spin
            form.addRow(name,spin)
        self.buttons(form,[("应用位置与尺寸",self.position)])
        self.resize_mode = QComboBox()
        self.resize_mode.addItems(["宽高一致","仅同宽","仅同高","按宽度等比缩放","按高度等比缩放"])
        form.addRow("批量尺寸",self.resize_mode)
        self.buttons(form,[("按选区首张匹配",self.match_size)])
        self.axis_info = QLabel()
        self.axis_info.setWordWrap(True)
        self.axis_info.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.axis_info)
        self.buttons(form,[("共用 X…",lambda:self.edit_axis("x")),("共用 Y…",lambda:self.edit_axis("y"))])
        self.buttons(form,[("选中同 X 轴",lambda:self.peers("x")),("选中同 Y 轴",lambda:self.peers("y"))])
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

    def add_grid(self):
        graph = self.graphs.currentData()
        if graph:
            item = self.page.item
            panels = [*item["panels"],dict(graph=graph,x=0,y=0,w=30,h=25)]
            arranged = grid_panels(dict(item,panels=panels),self.columns.value())
            self.page.selected = {len(arranged)-1}
            self.page.change(panels=arranged)

    def match_size(self):
        ids = sorted(self.page.selected)
        if len(ids)<2:
            raise ValueError("请先选择至少两张分图")
        panels = deepcopy(self.page.item["panels"])
        first = panels[ids[0]]
        mode = self.resize_mode.currentIndex()
        for i in ids[1:]:
            p = panels[i]
            if mode in (3,4):
                axis = "w" if mode==3 else "h"
                ratio = first[axis]/p[axis]
                p.update(w=p["w"]*ratio,h=p["h"]*ratio)
            else:
                if mode!=2:
                    p["w"] = first["w"]
                if mode!=1:
                    p["h"] = first["h"]
        self.page.change(panels=panels)

    def axis_sets(self,axis):
        item = self.page.item
        cfg = item["uniform"]
        if axis=="y" and cfg.get("share_y"):
            return [set(range(len(item["panels"])))]
        return [{i for i,p in enumerate(item["panels"]) if p["graph"] in g["graphs"]}
                for g in cfg.get("axis_groups",[]) if g["axis"]==axis]

    def peers(self,axis):
        page = self.page
        groups = [s for s in self.axis_sets(axis) if s & page.selected]
        if not groups:
            raise ValueError("请先选中属于该共轴组的分图")
        page.selected = set.union(*groups)
        page.sync()

    def position(self):
        if len(self.page.selected)==1:
            panels = deepcopy(self.page.item["panels"])
            panels[next(iter(self.page.selected))].update({k:w.value() for k,w in self.coords.items()})
            self.page.change(panels=panels)

    def bind(self,page):
        self.page = page
        self.load_settings()
        self.anchor.clear()
        self.anchor.addItem("整页",None)
        for i,panel in enumerate(page.item["panels"]):
            prefix = chr(65+i) if page.item["labels"] else str(i+1)
            self.anchor.addItem(prefix+" · "+self.doc.book.items[panel["graph"]]["name"],panel["graph"])
        if page.notes.index is not None and page.notes.index<len(page.notes.data):
            self.anchor.setCurrentIndex(max(0,self.anchor.findData(page.notes.data[page.notes.index].get("anchor"))))
        links = [axis.upper()+" 轴  "+"、".join(chr(65+i) if page.item["labels"] else str(i+1)
                 for i in sorted(group)) for axis in ("x","y") for group in self.axis_sets(axis)]
        self.axis_info.setText("共轴组  "+"   /   ".join(links) if links else "当前各分图坐标轴独立")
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
        if panel:
            source = " → ".join(self.doc.book.items[k]["name"] for k in self.doc.book.lineage(panel["graph"]))
        else:
            source = "双击分图打开来源"
        self.info.setText(f"{n} 张分图 · {source}")
