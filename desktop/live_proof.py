"""Read-only, screen-resolution proof using current output rather than edit handles."""
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPixmap,QPainter,QColor,QImage
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QCheckBox,QPushButton,QSizePolicy
from result_preview import Image
from preflight import graph_checks,show_report


def compose_page(page):
    from layout_output import bounds
    from note_paint import paint
    item = page.item
    job = page.job
    if not job.images or len(job.images)!=len(item["panels"]):
        return None
    s = 1200/max(item["width"],item["height"])
    out = QPixmap(round(item["width"]*s),round(item["height"]*s))
    out.fill(QColor("white"))
    p = QPainter(out)
    try:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for i,x,y,w,h in bounds(item):
            pix = job.images[i]
            p.drawPixmap(QRectF(x*s,y*s,w*s,h*s),pix,QRectF(pix.rect()))
        if job.legend is not None:
            p.drawPixmap(out.rect(),job.legend)
        if item["labels"]:
            font = p.font()
            font.setFamily(item["uniform"].get("family","DejaVu Sans"))
            font.setPixelSize(round(12*s*25.4/72))
            font.setBold(True)
            p.setFont(font)
            for i,panel in enumerate(item["panels"]):
                p.drawText(QRectF(panel["x"]*s,panel["y"]*s,30*s,12*s),
                           Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop,chr(65+i))
        paint(p,item,item.get("annotations",[]),lambda i:job.images[i].toImage(),s)
    finally:
        p.end()
    return out


def picture(page):
    if page.render_key and len(page.render_key)==3 and not page.rendered:
        return None
    if page.external is not None and not page.external.isNull():
        return page.external
    if not page.groups or page.problem:
        return None
    page.proof_only = True
    hits = page.hits
    try:
        pix = QPixmap(page.size())
        page.render(pix,renderFlags=QWidget.RenderFlag.DrawWindowBackground)
        return pix
    finally:
        page.proof_only = False
        page.hits = hits


class Proof(QWidget):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.key = None
        self.image = Image()
        self.image.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.image.setFixedHeight(195)
        self.gray = QCheckBox("灰度校样 · 不改变导出颜色")
        self.gray.toggled.connect(self.refresh)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.report = QPushButton("投稿检查")
        self.report.clicked.connect(lambda:show_report(self,self.issues))
        self.issues = []
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        for w in (self.image,self.gray,self.info,self.report):
            box.addWidget(w)
        self.setMinimumHeight(295)
        self.timer = QTimer(self)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)

    def showEvent(self,event):
        self.key = None
        self.refresh()
        self.timer.start()

    def hideEvent(self,event):
        self.timer.stop()

    def refresh(self):
        doc = self.doc
        p = doc.tabs.currentWidget()
        if not p or getattr(p,"object_uid",None)!=doc.current:
            return
        obj = doc.book.items[doc.current]
        if obj["kind"]=="layout":
            job = p.job
            stamp = (obj,job.message,tuple(x.cacheKey() for x in job.images))
        elif obj["kind"]=="graph":
            stamp = (obj,p.external.cacheKey() if p.external else None,p.graph_message,
                     p.render_key,p.rendered is not None,p.groups,p.problem,p.size())
        else:
            return
        key = (doc.current,self.gray.isChecked(),stamp)
        if self.key==key:
            return
        self.key = key
        if obj["kind"]=="layout":
            pix = compose_page(p)
            self.issues = job.checks()
            caption = f"{obj['width']:g} × {obj['height']:g} mm · {obj['dpi']} dpi"
        else:
            pix = picture(p)
            self.issues = graph_checks(doc)
            spec = obj.get("appearance",{}).get("fine",{}).get("publication",{})
            caption = "原图比例"
            if "width_mm" in spec and "height_mm" in spec:
                caption = f"{spec['width_mm']:g} × {spec['height_mm']:g} mm"
            if "dpi" in spec:
                caption += f" · {spec['dpi']} dpi"
        if pix and self.gray.isChecked():
            pix = QPixmap.fromImage(pix.toImage().convertToFormat(QImage.Format.Format_Grayscale8))
        self.image.display(pix)
        if not pix:
            self.image.setText("等待最新图形 · 请检查来源或绘制状态")
        self.info.setText(caption+" · 屏幕预览")
        self.report.setText(f"投稿检查 · {len(self.issues)} 项提示")
