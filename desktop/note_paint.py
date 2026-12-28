"""Same physical geometry for screen and publication layers."""
from math import atan2,cos,sin
from PySide6.QtCore import QPointF,QRectF,Qt,QSizeF,QSize
from PySide6.QtGui import (QColor,QPainter,QImage,QPen,QFont,QFontMetricsF,
                           QPageSize,QPdfWriter,QPolygonF)
from layout_notes import geometry,crop_rect,PT

U = 20


def label(n):
    return (str(n["length"])+" " if n["kind"]=="scale" else "")+n["text"]


def font(n):
    f = QFont("Arial")
    f.setPixelSize(round(n["font"]*PT*U))
    return f


def bounds(item,n):
    x,y,w,h = geometry(item,n)
    r = QRectF(x,y,w,h).normalized()
    if "text" in n:
        m = QFontMetricsF(font(n))
        h = m.height()/U
        r = QRectF(x,y-h if w else y,max(w,m.horizontalAdvance(label(n))/U),h)
    return r


def paint(p,item,notes,get_image,scale):
    p.save()
    try:
        p.scale(scale/U,scale/U)
        p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        for n in notes:
            k,color = n["kind"],QColor(n["color"])
            pen = QPen(color,n["stroke"]*PT*U)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            x,y,w,h = [v*U for v in geometry(item,n)]
            a,b = QPointF(x,y),QPointF(x+w,y+h)
            r = QRectF(a,b)
            if k=="inset":
                i,src = crop_rect(item,n)
                region = QRectF(*(v*U for v in src))
                p.drawRect(region)
                p.drawLine(region.center(),r.center())
                image = get_image(i)
                p.fillRect(r,QColor("white"))
                if image is not None and not image.isNull():
                    u,v,c,d = n["crop"]
                    iw,ih = image.width(),image.height()
                    source = QRectF(u*iw,v*ih,c*iw,d*ih)
                    ratio = min(w/source.width(),h/source.height())
                    target = QRectF(0,0,source.width()*ratio,source.height()*ratio)
                    target.moveCenter(r.center())
                    p.drawImage(target,image,source)
            if k in ("box","inset"):
                p.drawRect(r)
            elif k!="text":
                p.drawLine(a,b)
                if k=="arrow":
                    angle = atan2(h,w)
                    size = min((w*w+h*h)**.5,(1.8+n["stroke"]*.6)*U)
                    p.save()
                    p.setBrush(color)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawPolygon(QPolygonF([b]+[b-QPointF(cos(t),sin(t))*size for t in (angle-.42,angle+.42)]))
                    p.restore()
            if "text" in n:
                p.setFont(font(n))
                m = QFontMetricsF(p.font())
                p.drawText(QPointF(x,y+m.ascent()-(m.height() if w else 0)),label(n))
    finally:
        p.restore()


def overlay(folder,item,ext,canvas=None):
    W,H = item["width"],item["height"]
    path = folder/("notes."+ext)
    if ext=="png":
        device = canvas
    elif ext=="pdf":
        device = QPdfWriter(str(path))
        device.setResolution(1200)
        device.setPageSize(QPageSize(QSizeF(W,H),QPageSize.Unit.Millimeter,"Layout",QPageSize.SizeMatchPolicy.ExactMatch))
        from PySide6.QtCore import QMarginsF
        device.setPageMargins(QMarginsF())
    else:
        from PySide6.QtSvg import QSvgGenerator
        device = QSvgGenerator()
        device.setFileName(str(path))
        device.setSize(QSize(round(W*U),round(H*U)))
        device.setViewBox(QRectF(0,0,W*U,H*U))
    def image(i):
        img = QImage(str(folder/str(i)/"out.png"))
        if img.isNull():
            raise ValueError("无法读取放大区域")
        return img
    painter = QPainter(device)
    if not painter.isActive():
        raise ValueError("标注层创建失败")
    try:
        paint(painter,item,item["annotations"],image,U if ext=="svg" else device.width()/W)
    finally:
        painter.end()
    return path
