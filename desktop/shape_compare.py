"""Compare 2–4 actual candidate renders, each with its own target mapping."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,
                               QPushButton,QScrollArea,QSlider,QFrame)
from native_ui import publish


class Compare(QDialog):
    def __init__(self,d):
        super().__init__(d)
        self.setWindowTitle("Graph · 并排比较")
        self.chosen = None
        self.panes = []
        self.syncing = False
        self.ui = d
        self.stamp = d.worker.current()
        self.epoch = d.worker.epoch
        self.setStyleSheet("QFrame#candidate{background:white;border:1px solid #d2dfe3;border-radius:8px;}"
                           "QScrollArea{border:none;background:white}")
        main = QVBoxLayout(self)
        tools = QHBoxLayout()
        self.caption = QLabel("独立轴范围 · 双击局部放大")
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setWordWrap(True)
        tools.addWidget(self.caption)
        self.common = QPushButton("统一 Y 轴")
        self.common.setCheckable(True)
        tools.addWidget(self.common)
        tools.addStretch()
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(100,350)
        self.zoom.setFixedWidth(155)
        self.percent = QLabel("100%")
        tools.addWidget(self.percent)
        tools.addWidget(self.zoom)
        reset = QPushButton("适应窗口")
        reset.clicked.connect(lambda:self.zoom.setValue(100))
        tools.addWidget(reset)
        main.addLayout(tools)
        grid = QGridLayout()
        main.addLayout(grid,1)
        for i,(key,(pix,fine,hints)) in enumerate(d.pins.items()):
            frame = QFrame()
            frame.setObjectName("candidate")
            grid.addWidget(frame,i//2,i%2)
            col = QVBoxLayout(frame)
            row = QHBoxLayout()
            title = QLabel(chr(65+i)+"   "+key[0])
            title.setTextFormat(Qt.TextFormat.PlainText)
            title.setStyleSheet("font-weight:600;color:#14635e")
            title.setWordWrap(True)
            row.addWidget(title,1)
            use = QPushButton("采用此图型")
            use.clicked.connect(lambda _,value=fine:self.choose(value))
            row.addWidget(use)
            col.addLayout(row)
            area = QScrollArea()
            area.setAlignment(Qt.AlignmentFlag.AlignCenter)
            view = QLabel()
            area.setWidget(view)
            view.setCursor(Qt.CursorShape.CrossCursor)
            view.setToolTip("双击以此处为中心放大，再次双击恢复")
            view.installEventFilter(self)
            col.addWidget(area,1)
            self.panes.append((area,view,pix))
            for axis,bar in enumerate([area.horizontalScrollBar(),area.verticalScrollBar()]):
                bar.valueChanged.connect(lambda _,a=axis,b=bar:self.scroll(a,b))
            target = "   ".join(f"{name} ← {int(slot)+1}" for name,slot in key[1])
            note = QLabel()
            note.setTextFormat(Qt.TextFormat.PlainText)
            hidden = [name for name,_ in key[1] if "no_error" in fine["layers"][name]]
            warning = "主误差线已隐藏 · "+"、".join(hidden) if hidden else "请核对误差和标注"
            note.setText((target if len(target)<=62 else target[:60]+"…")+"\n"+warning)
            note.setToolTip(target+"\n"+"\n".join(hints))
            note.setWordWrap(True)
            col.addWidget(note)
        from compare_axes import Shared
        self.shared = Shared(self)
        self.common.toggled.connect(self.shared.toggle)
        self.zoom.valueChanged.connect(self.scale)
        bounds = self.screen().availableGeometry()
        self.resize(min(bounds.width()-60,1180),min(bounds.height()-80,670 if len(self.panes)==2 else 850))

    def eventFilter(self,view,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.MouseButtonDblClick and event.button()==Qt.MouseButton.LeftButton:
            x,y = event.position().x()/max(1,view.width()),event.position().y()/max(1,view.height())
            if self.zoom.value()>100:
                self.zoom.setValue(100)
            else:
                self.zoom.setValue(260)
                def center():
                    self.syncing = True
                    for area,label,_ in self.panes:
                        area.horizontalScrollBar().setValue(round(x*label.width()-area.viewport().width()/2))
                        area.verticalScrollBar().setValue(round(y*label.height()-area.viewport().height()/2))
                    self.syncing = False
                QTimer.singleShot(0,self,center)
            return True
        return super().eventFilter(view,event)

    def scroll(self,axis,bar):
        if self.syncing or not bar.maximum():
            return
        self.syncing = True
        for area,_,_ in self.panes:
            other = area.verticalScrollBar() if axis else area.horizontalScrollBar()
            if other!=bar:
                other.setValue(round(other.maximum()*bar.value()/bar.maximum()))
        self.syncing = False

    def resizeEvent(self,event):
        super().resizeEvent(event)
        QTimer.singleShot(0,self,self.scale)

    def scale(self):
        factor = self.zoom.value()/100
        self.percent.setText(f"{self.zoom.value()}%")
        for area,view,pix in self.panes:
            size = area.maximumViewportSize()*factor
            image = pix.scaled(size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            view.resize(image.size())
            view.setPixmap(image)

    def choose(self,fine):
        self.chosen = fine
        self.accept()


def compare(d):
    d.worker.drop.clear()
    dialog = Compare(d)
    try:
        if dialog.exec() and dialog.chosen is not None:
            if (dialog.stamp is None or dialog.stamp!=d.worker.stamp or dialog.epoch!=d.worker.epoch
                    or dialog.stamp!=d.worker.current()):
                raise ValueError("图形已更新，请重新比较")
            publish(d.panel,dialog.chosen)
            d.applied()
    except ValueError as exc:
        d.feedback.setText(str(exc))
    finally:
        dialog.deleteLater()
