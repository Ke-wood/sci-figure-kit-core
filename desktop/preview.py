"""Synthetic data only. The preview deliberately performs no inferential testing."""
import math
from linked import interval, summarize

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 280)
        self.groups = []
        self.problem = ""
        self.error = "SD"
        self.points = True
        self.style = "dot"
        self.external = None

    def refresh(self, rows, error, points):
        self.error, self.points = error, points
        self.problem = ""
        try:
            self.groups = summarize(rows, error)
        except ValueError as exc:
            self.groups, self.problem = [], str(exc)
        self.update()

    def display(self, result, error, points, style):
        self.external = None
        self.groups, self.problem = result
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
            img = self.external.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width()-img.width())//2,(self.height()-img.height())//2,img)
            return
        if self.problem or not self.groups:
            p.drawText(self.rect(), center | Qt.TextFlag.TextWordWrap, self.problem)
            return
        left, top = 80, 70
        width, height = self.width()-left-24, self.height()-top-72
        extents = [v for _, vals, m, e in self.groups for v in (*vals, *interval(m,e))]
        if self.style == "bar":
            extents.append(0)
        lo, hi = min(extents), max(extents)
        pad = (hi-lo)*0.13 or max(abs(lo)*0.1, 1)
        lo, hi = lo-pad, hi+pad
        def y(v):
            return top + height * (hi-v)/(hi-lo)
        label = "Median [Q1, Q3]" if self.error == "IQR" else f"Mean ± {self.error}"
        p.drawText(20, 31, "Response (a.u.)     •     " + label)
        target = (hi-lo)/6
        unit = 10 ** math.floor(math.log10(target)) if target > 1e-300 else 1
        tick = next(f * unit for f in (1, 2, 2.5, 5, 10, 20) if f * unit >= target)
        for i in range(math.ceil(lo/tick), math.floor(hi/tick)+1):
            v = i * tick
            pos = y(v)
            p.setPen(QColor("#e6ebef"))
            p.drawLine(QPointF(left, pos), QPointF(left+width, pos))
            p.setPen(ink)
            p.drawText(QRectF(0, pos-12, left-9, 24), Qt.AlignmentFlag.AlignRight |
                       Qt.AlignmentFlag.AlignVCenter, f"{v:.4g}")
        step = width/len(self.groups)
        for i, (name, vals, m, e) in enumerate(self.groups):
            x = left + step*(i+0.5)
            color = QColor(("#167c79", "#475db0", "#bb6332")[i % 3])
            low, high = interval(m, e)
            if self.style == "bar":
                fill = QColor(color)
                fill.setAlpha(80)
                p.fillRect(QRectF(x-step*0.31, min(y(0), y(m)), step*0.62, abs(y(0)-y(m))), fill)
            if self.points:
                p.setPen(QPen(color, 1.5))
                for k, v in enumerate(vals):
                    offset = (-1 if k % 2 else 1) * (1+k//2)*min(11, step*0.25/math.ceil(len(vals)/2))
                    p.drawEllipse(QPointF(x+offset, y(v)), 3.5, 3.5)
            p.setPen(QPen(ink, 2))
            p.drawLine(QPointF(x, y(low)), QPointF(x, y(high)))
            for v in (low, high):
                p.drawLine(QPointF(x-7, y(v)), QPointF(x+7, y(v)))
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y(m)), 5, 5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            label = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(step)-3)
            p.drawText(QRectF(x-step/2, top+height+9, step, 48), center, f"{label}\nn = {len(vals)}")
