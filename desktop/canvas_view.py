"""Hit testing in normalized figure coordinates, also for letterboxed images."""
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QPen,QPolygonF
from PySide6.QtWidgets import QWidget,QApplication
from canvas_spec import symbol_style
from alignment import align,draw_guides
from canvas_navigation import Viewport

MOVABLE = ("text","title","sig","legend")


class Canvas(QWidget):
    def __init__(self):
        super().__init__()
        self.panel = None
        self.chosen = set()
        self.fixed_selection = set()
        self.native_mode = False
        self.svg_mode = False
        self.svg_drag = None
        self.editor = None
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.clear_map()
        self.viewport_state = Viewport(self)
        self.setMouseTracking(True)
        self.setToolTip("双击轴或文字编辑 · Ctrl / Shift 多选后右键批改 · 拖动文字、图例或显著性标注 · Esc 取消")

    def cancel_marks(self):
        self.mark_drag = self.click_pos = None
        self.unsetCursor()
        if getattr(self,"marquee",None):
            from layer_tree import cancel
            cancel(self)

    def clear_map(self):
        if self.native_mode:
            self.cancel_marks()
        self.svg_drag = None
        from direct_edit import dismiss
        dismiss(self)
        self.guides = (None,None)
        self.hits = []
        self.drop_slots = {}
        self.comparisons = {}
        self.marks = {}
        self.mark_drag = None
        self.drag = self.pending = self.hover = self.early_press = None
        self.unsetCursor()

    def active(self):
        return self.panel is not None and self.panel.doc.tabs.currentWidget() is self

    def enterEvent(self,event):
        if self.active():
            self.panel.ensure_map(self)
        super().enterEvent(event)

    def frame(self):
        if getattr(self,"proof_only",False):
            return QRectF(self.rect())
        return self.viewport_state.frame()

    def box(self,hit):
        f = self.frame()
        x,y,w,h = hit[2]
        # Normalized moves are stored at seven decimals. Stabilize half-pixel
        # centers before Qt converts the result to an integer pointer position.
        rect = QRectF(f.x()+x*f.width(),f.y()+y*f.height(),w*f.width(),h*f.height())
        c = rect.center()
        rect.moveCenter(QPointF(round(c.x(),3),round(c.y(),3)))
        return rect

    def local_hit(self,kind,key,rect,label=""):
        self.hits.append((kind,key,[rect.x()/self.width(),rect.y()/self.height(),
                                    rect.width()/self.width(),rect.height()/self.height()],label))

    def hit(self,pos):
        f = self.frame()
        if not f.contains(pos):
            return None
        x,y = (pos.x()-f.x())/f.width(),(pos.y()-f.y())/f.height()
        pad,dy = 4/f.width(),4/f.height()
        best = None
        distance = float("inf")
        for item in reversed(self.hits):
            kind,key,(a,b,w,h),label = item
            if a-pad<=x<=a+w+pad and b-dy<=y<=b+h+dy:
                if kind=="hybrid" and w*h>.20 and min((x-a)/pad,(a+w-x)/pad,(y-b)/dy,(b+h-y)/dy)>1:
                    continue
                if kind in MOVABLE:
                    return item
                score = ((x-a-w/2)/pad)**2+((y-b-h/2)/dy)**2 if kind=="point" else (
                    30 if kind=="error" else 40 if kind=="axis" else
                    45+min(4,w*h*10) if kind=="native" else 50)
                if score<distance:
                    distance,best = score,item
        return best

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.active():
            self.svg_drag = None
            self.mark_drag = None
            if self.native_mode:
                from mark_drag import pick
                selected = pick(self,event.position())
                if selected:
                    self.click_pos = None
                    self.panel.inspect(("native",selected,[],""))
                    return
            if self.svg_mode:
                from overlay_edit import safe,edit_at
                if safe(self,lambda:edit_at(self,event.position())):
                    return
            self.drag = self.early_press = None
            self.select_at(event.position())
            event.accept()

    def select_at(self,pos):
        from direct_edit import dismiss
        dismiss(self)
        self.click_pos = None
        if not self.hits and self.panel.ensure_map(self):
            self.pending = (QPointF(pos),None)
            return
        item = self.hit(pos)
        from canvas_edit import edit
        item = item or ("title","title",[.25,.02,.5,.04],"图标题")
        self.panel.inspect(item)
        edit(self,item)

    def mousePressEvent(self,event):
        if not self.active() or event.button()!=Qt.MouseButton.LeftButton:
            return
        if self.editor:
            self.editor.close_editor()
        self.setFocus()
        from direct_edit import dismiss
        dismiss(self)
        self.click_pos = event.position()
        if self.native_mode:
            from mark_drag import begin
            if begin(self,event):
                return
        if self.svg_mode and self.hits:
            from overlay_edit import locate
            target = locate(self,event.position())
            if target:
                self.click_pos = None
                self.chosen.clear()
                self.fixed_selection = {("hybrid",str(target[0]))}
                self.svg_drag = (target,event.position())
                self.svg_delta = QPointF()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.update()
                return
        if not self.hits and self.panel.ensure_map(self):
            self.early_press = event.position()
            return
        item = self.hit(event.position())
        if not (self.native_mode and not item and event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)):
            self.fixed_selection.clear()
        if not item:
            from layer_tree import start
            start(self,event)
            if self.marquee[1]:
                return
        elif item[0] not in MOVABLE:
            self.fixed_selection.add(tuple(item[:2]))
        if item and item[0] in MOVABLE and event.modifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier):
            self.chosen.symmetric_difference_update({item[1]})
            self.update()
            return
        if not item or item[1] not in self.chosen:
            self.chosen.clear()
            self.update()
        if item and item[0] in MOVABLE:
            self.guides = (None,None)
            self.drag = (item,event.position(),QPointF())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def aligned(self,item,d,alt):
        rect = self.union_box(item)
        for h in self.selected_hits():
            rect = rect.united(self.union_box(h))
        others = [self.box(h) for h in self.hits if h[0] in MOVABLE and h[1]!=item[1] and h[1] not in self.chosen]
        d,self.guides = align(self,rect,others,self.frame(),d,alt)
        return d

    def mouseMoveEvent(self,event):
        if self.mark_drag:
            from mark_drag import move
            move(self,event)
            return
        if self.svg_drag:
            self.svg_delta = event.position()-self.svg_drag[1]
            self.update()
            return
        from layer_tree import sweep
        if sweep(self,event):
            return
        if self.drag:
            item,start,_ = self.drag
            self.drag = item,start,self.aligned(item,event.position()-start,event.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.update()
        else:
            item = self.hit(event.position())
            if item!=self.hover:
                self.hover = item
                self.setCursor(Qt.CursorShape.OpenHandCursor if item and item[0] in MOVABLE else
                               Qt.CursorShape.PointingHandCursor if item else Qt.CursorShape.ArrowCursor)
                self.update()

    def mouseReleaseEvent(self,event):
        if self.mark_drag:
            from mark_drag import release
            release(self,event)
            return
        if self.svg_drag:
            from overlay_edit import safe,translate
            target,start = self.svg_drag
            self.svg_drag = None
            self.unsetCursor()
            self.update()
            delta = event.position()-start
            if delta.manhattanLength()>=QApplication.startDragDistance():
                safe(self,lambda:translate(self,target,delta))
            return
        from layer_tree import sweep
        if sweep(self,event,True):
            return
        from direct_edit import graph
        start_pos = getattr(self,"click_pos",None)
        self.click_pos = None
        if (self.active() and start_pos is not None and event.button()==Qt.MouseButton.LeftButton
                and (event.position()-start_pos).manhattanLength()<QApplication.startDragDistance()):
            selected = self.hit(event.position())
            if selected and selected[0] in MOVABLE:
                if not event.modifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier):
                    self.chosen.add(selected[1])
                if selected[1] not in self.chosen:
                    selected = next(iter(self.selected_hits()),None)
            graph(self,selected,event.position())
            self.update()
        if self.early_press is not None:
            start,self.early_press = self.early_press,None
            if not self.hits and (event.position()-start).manhattanLength()<QApplication.startDragDistance():
                self.pending = (start,"click")
            if (event.position()-start).manhattanLength()>=QApplication.startDragDistance():
                if not self.hits:
                    self.pending = (start,event.position())
                else:
                    self.finish_move(start,event.position())
            return
        if not self.drag or event.button()!=Qt.MouseButton.LeftButton:
            return
        item,start,_ = self.drag
        self.drag = self.hover = None
        self.unsetCursor()
        self.update()
        self.finish_move(start,event.position(),item,event.modifiers() & Qt.KeyboardModifier.AltModifier)

    def finish_move(self,start,end,item=None,alt=False):
        item = item or self.hit(start)
        if not item or item[0] not in MOVABLE:
            return
        d = end-start
        if self.active() and d.manhattanLength()>=QApplication.startDragDistance():
            d = self.aligned(item,d,alt)
            f = self.frame()
            b = self.union_box(item)
            for h in self.selected_hits():
                b = b.united(self.union_box(h))
            dx = max(f.left()-b.left(),min(d.x(),f.right()-b.right()))
            dy = max(f.top()-b.top(),min(d.y(),f.bottom()-b.bottom()))
            self.panel.move_label(item,dx/f.width(),dy/f.height())

    def keyPressEvent(self,event):
        from direct_edit import dismiss,nudge
        if nudge(self,event):
            return
        if event.key()==Qt.Key.Key_Escape:
            self.mark_drag = None
            self.svg_drag = None
            dismiss(self)
            self.click_pos = None
            self.chosen.clear()
            self.fixed_selection.clear()
            self.drag = self.hover = self.pending = self.early_press = None
            self.unsetCursor()
            self.update()
        else:
            super().keyPressEvent(event)

    def leaveEvent(self,event):
        self.hover = None
        self.update()
        super().leaveEvent(event)

    def union_box(self,item):
        box = self.box(item)
        if item[0]=="sig":
            for other in self.hits:
                if other[:2]==item[:2]:
                    box = box.united(self.box(other))
        return box

    def selected_hits(self):
        return [h for h in self.hits if h[0] in MOVABLE and h[1] in self.chosen]

    def overlay(self,p):
        if getattr(self,"proof_only",False):
            return
        p.save()
        p.setPen(QPen(QColor("#127b76"),2))
        if self.native_mode and self.marks:
            from mark_drag import paint
            paint(self,p)
        if self.fixed_selection:
            for h in self.hits:
                if tuple(h[:2]) in self.fixed_selection:
                    p.drawRoundedRect(self.box(h).adjusted(-2,-2,2,2),3,3)
        if self.svg_drag:
            start = self.svg_drag[1]
            p.drawLine(start,start+self.svg_delta)
            p.drawEllipse(start+self.svg_delta,4,4)
        for h in self.selected_hits():
            rect = self.union_box(h).adjusted(-3,-3,3,3)
            if self.drag:
                rect.translate(self.drag[2])
            p.drawRoundedRect(rect,3,3)
        p.restore()
        item = self.drag[0] if self.drag else self.hover
        if not item:
            return
        box = self.union_box(item).adjusted(-3,-3,3,3)
        if self.drag:
            box.translate(self.drag[2])
        p.save()
        p.setPen(QPen(QColor("#127b76"),1,Qt.PenStyle.DashLine))
        p.setBrush(QColor(14,135,130,24))
        p.drawRoundedRect(box,3,3)
        if self.drag:
            p.drawText(box,Qt.AlignmentFlag.AlignCenter,item[3])
            draw_guides(p,self.frame(),self.guides)
        p.restore()

    def draw_points(self,p,fine,name,points,color,r):
        s = symbol_style(fine,name)
        p.save()
        p.setOpacity(s.get("alpha",100)/100)
        edge = s.get("edge",color)
        width = s["width"]*self.logicalDpiX()/720 if "width" in s else 1.5
        p.setPen(Qt.PenStyle.NoPen if edge=="none" or not width else QPen(QColor(edge),width))
        fill = s.get("fill",color if s.get("edge")=="none" or not width else "none")
        p.setBrush(Qt.BrushStyle.NoBrush if fill=="none" else QColor(fill))
        shape = s.get("shape","circle")
        polygons = {"triangle":[(0,-1),(1,1),(-1,1)],"diamond":[(0,-1),(1,0),(0,1),(-1,0)],
                    "cross":[(-1,-.3),(-.3,-.3),(-.3,-1),(.3,-1),(.3,-.3),(1,-.3),
                             (1,.3),(.3,.3),(.3,1),(-.3,1),(-.3,.3),(-1,.3)]}
        for x,y in points:
            rect = QRectF(x-r,y-r,2*r,2*r)
            if not p.clipBoundingRect().intersects(rect):
                continue
            self.local_hit("point",name,rect)
            if shape=="circle":
                p.drawEllipse(rect)
            elif shape=="square":
                p.drawRect(rect)
            else:
                p.drawPolygon(QPolygonF([QPointF(x+r*i,y+r*j) for i,j in polygons[shape]]))
        p.restore()
