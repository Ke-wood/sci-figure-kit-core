"""Synthetic data only. The preview deliberately performs no inferential testing."""
import math
from graph_history import GraphHistory
from graph_axes import axis_values
from linked import interval, summarize
from graph_style import COLORS, defaults

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from canvas_view import Canvas


class Preview(Canvas):
    def __init__(self):
        super().__init__()
        self.history = GraphHistory()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(340, 280)
        self.groups = []
        self.problem = ""
        self.error = "SD"
        self.points = True
        self.style = "dot"
        self.external = None
        self.render_key = self.rendered = self.last_source = None
        self.graph_message = ""
        self.appearance = None

    def refresh(self, rows, error, points):
        self.error, self.points = error, points
        self.problem = ""
        try:
            self.groups = summarize(rows, error)
        except ValueError as exc:
            self.groups, self.problem = [], str(exc)
        self.update()

    def display(self, result, error, points, style, appearance=None):
        self.external = None
        self.clear_map()
        self.appearance = appearance
        self.render_key = self.rendered = self.last_source = None
        self.graph_message = ""
        self.groups, self.problem = result
        self.axis = None
        if self.groups and not self.problem:
            extents = [v for _, vals, m, e in self.groups for v in (*vals, *interval(m,e))]
            if style=="bar":
                extents.append(0)
            lo,hi = min(extents),max(extents)
            pad = (hi-lo)*0.13 or max(abs(lo)*0.1,1)
            spec = (appearance or {}).get("fine",{}).get("axes",{}).get("y",{})
            try:
                self.axis = axis_values(spec,lo-pad,hi+pad)
                if self.axis[0]>lo or self.axis[1]<hi:
                    self.graph_message = "范围可能遮挡观测值或误差线"
            except ValueError as exc:
                self.problem = self.graph_message = str(exc)
        self.error, self.points, self.style = error, points, style
        if len(self.groups) > 12:
            self.groups, self.problem = [], "单图最多显示 12 组，请查看来源分析表"
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        ink = QColor("#223548")
        p.setPen(ink)
        center = Qt.AlignmentFlag.AlignCenter
        if self.external is not None and not self.external.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(self.frame(),self.external,QRectF(self.external.rect()))
            self.overlay(p)
            return
        if self.problem or not self.groups:
            p.drawText(self.rect(), center | Qt.TextFlag.TextWordWrap, self.problem)
            return
        self.hits = []
        p.save()
        f = self.frame()
        p.translate(f.topLeft())
        p.scale(f.width()/self.width(),f.height()/self.height())
        prefs = self.appearance or defaults({})
        font = p.font()
        font.setPointSizeF(max(5,font.pointSizeF()*prefs["font"]/100))
        p.setFont(font)
        weight = prefs["stroke"]/100
        marker = prefs["marker"]/100
        left, top = 80, 90 if prefs["title"] else 70
        width, height = self.width()-left-24, self.height()-top-72
        extents = [v for _, vals, m, e in self.groups for v in (*vals, *interval(m,e))]
        if self.style == "bar":
            extents.append(0)
        lo, hi = min(extents), max(extents)
        pad = (hi-lo)*0.13 or max(abs(lo)*0.1, 1)
        lo,hi,ticks = getattr(self,"axis",None) or (lo-pad,hi+pad,None)
        fine = prefs.get("fine",{})
        def y(v):
            return top + height * max(-2,min(3,(hi-v)/(hi-lo)))
        label = "Median [Q1, Q3]" if self.error == "IQR" else f"Mean ± {self.error}"
        self.local_hit("axis","y",QRectF(0,top,left,height))
        def text_at(key,caption,rect,kind="text"):
            dx,dy = fine.get("moves",{}).get(key,[0,0])
            rect.translate(dx*self.width(),dy*self.height())
            self.local_hit(kind,key,rect,caption)
            p.drawText(rect,center,caption)
        def heading(key,caption,pos):
            size = p.fontMetrics()
            text_at(key,caption,QRectF(20,pos-size.ascent(),size.horizontalAdvance(caption)+2,size.height()),
                    "title" if key=="title" else "text")
        if prefs["title"]:
            heading("title",p.fontMetrics().elidedText(prefs["title"],Qt.TextElideMode.ElideRight,self.width()-40),27)
        heading("summary","Response (a.u.)     •     " + label,top-35)
        target = (hi-lo)/6
        unit = 10 ** math.floor(math.log10(target)) if target > 1e-300 else 1
        tick = next(f * unit for f in (1, 2, 2.5, 5, 10, 20) if f * unit >= target)
        if ticks is None:
            ticks = [i*tick for i in range(math.ceil(lo/tick),math.floor(hi/tick)+1)]
        for v in ticks:
            pos = y(v)
            p.setPen(QColor("#e6ebef"))
            if prefs["grid"]:
                p.drawLine(QPointF(left, pos), QPointF(left+width, pos))
            p.setPen(ink)
            p.drawText(QRectF(0, pos-12, left-9, 24), Qt.AlignmentFlag.AlignRight |
                       Qt.AlignmentFlag.AlignVCenter, f"{v:.4g}")
        step = width/len(self.groups)
        for i, (name, vals, m, e) in enumerate(self.groups):
            x = left + step*(i+0.5)
            palette = COLORS[prefs["theme"]] if self.appearance else ("#167c79", "#475db0", "#bb6332")
            color = QColor(fine.get("colors",{}).get(name,palette[i % len(palette)]))
            p.save()
            p.setClipRect(QRectF(left,top,width,height))
            low, high = interval(m, e)
            if self.style == "bar":
                fill = QColor(color)
                fill.setAlpha(80)
                p.fillRect(QRectF(x-step*0.31, min(y(0), y(m)), step*0.62, abs(y(0)-y(m))), fill)
            if self.points:
                points = []
                for k, v in enumerate(vals):
                    offset = (-1 if k % 2 else 1) * (1+k//2)*min(11, step*0.25/math.ceil(len(vals)/2))
                    points.append((x+offset,y(v)))
                self.draw_points(p,fine,name,points,color,3.5*marker)
            self.local_hit("error","",QRectF(x-3,y(high),6,y(low)-y(high)))
            pen = QPen(QColor(fine.get("ink",ink)),2*weight*fine.get("width",100)/100)
            pen.setStyle({"dashed":Qt.PenStyle.DashLine,"dotted":Qt.PenStyle.DotLine}.get(
                fine.get("line"),Qt.PenStyle.SolidLine))
            p.setPen(pen)
            p.drawLine(QPointF(x, y(low)), QPointF(x, y(high)))
            pen.setStyle(Qt.PenStyle.SolidLine)
            p.setPen(pen)
            cap = fine["cap"]*self.logicalDpiX()/72 if "cap" in fine else 7
            if cap:
                for v in (low, high):
                    p.drawLine(QPointF(x-cap, y(v)), QPointF(x+cap, y(v)))
            p.restore()
            p.save()
            p.setClipRect(QRectF(left,top,width,height))
            p.setPen(QPen(ink,2*weight))
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y(m)), 5*marker, 5*marker)
            p.restore()
            p.setPen(ink)
            label = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(step)-3)
            caption = f"{label}\nn = {len(vals)}"
            w = min(step,p.fontMetrics().horizontalAdvance(max(caption.splitlines(),key=len))+10)
            text_at("group:"+name,caption,QRectF(x-w/2,top+height+9,w,48))
        p.restore()
        self.overlay(p)
