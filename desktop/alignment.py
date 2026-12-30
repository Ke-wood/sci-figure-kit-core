"""Independent, application-wide controls for drag feedback and magnetic positioning."""
from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QPen,QColor


def preferences(widget):
    owner = widget
    while owner is not None:
        settings = getattr(owner,"options",None)
        if hasattr(settings,"value"):
            return tuple(settings.value("editing/"+k,True,type=bool) for k in ("guides","snap"))
        owner = owner.parentWidget()
    return True,True


def align(widget,bounds,others,frame,delta,alt=False,threshold=5):
    guides,snap = preferences(widget)
    if alt or not (guides or snap):
        return delta,(None,None)
    targets = [frame,*others]
    adjusted,lines = [],[]
    for attrs,d in [(("left","right"),delta.x()),(("top","bottom"),delta.y())]:
        def anchors(r):
            lo,hi = (getattr(r,k)() for k in attrs)
            return lo,(lo+hi)/2,hi
        a = anchors(bounds)
        error,line = min(((t-d-k,t) for o in targets for t in anchors(o) for k in a),key=lambda pair:abs(pair[0]))
        near = abs(error)<=threshold
        adjusted.append(d+error if snap and near else d)
        lines.append(line if guides and near else None)
    return QPointF(*adjusted),tuple(lines)


def draw_guides(p,area,lines,width=1):
    x,y = lines
    p.save()
    p.setPen(QPen(QColor("#d85375"),width,Qt.PenStyle.DashLine))
    if x is not None:
        p.drawLine(QPointF(x,area.top()),QPointF(x,area.bottom()))
    if y is not None:
        p.drawLine(QPointF(area.left(),y),QPointF(area.right(),y))
    p.restore()
