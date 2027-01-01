"""Sticky navigation for the existing context-sensitive inspector."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QScrollArea,QWidget,QGridLayout,QPushButton


class Inspector(QScrollArea):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.head = QWidget(self)
        self.head.setObjectName("propertyNav")
        self.grid = QGridLayout(self.head)
        self.grid.setContentsMargins(8,6,8,6)
        self.grid.setSpacing(4)
        self.buttons = {}
        self.signature = None
        self.uid = None
        self.head.hide()
        from selection_bar import SelectionBar
        self.context = SelectionBar(self)
        self.grid.addWidget(self.context,0,0,1,4)

    def showEvent(self,event):
        super().showEvent(event)
        self.context.timer.start()

    def hideEvent(self,event):
        self.context.timer.stop()
        super().hideEvent(event)

    def bind(self,kind):
        panel = self.doc.graph_panel
        if kind in ("graph","layout"):
            page = self.doc.pages.get(self.doc.current)
            if page is not None and not getattr(page,"context_watched",False):
                page.installEventFilter(self.context)
                page.context_watched = True
        if self.uid!=self.doc.current:
            self.uid = self.doc.current
            self.highlight(None)
            self.context.signature = None
            self.context.hide()
        if kind=="graph":
            targets = [("base","外观"),("layers","图层"),("hybrid","SVG")]
            if panel.layers.isHidden():
                targets.remove(("layers","图层"))
            fine = panel.fine
            for i in range(fine.section.count()):
                key = fine.section.itemData(i)
                targets.append((key,{0:"坐标轴",1:"配色",3:"显著性",4:"数据点",5:"文字",6:"出版",7:"主题"}.get(key,fine.section.itemText(i))))
        elif kind=="layout":
            targets = [(i,label) for i,label in enumerate(("排列","纸张","样式","位置","模板","标注"))]
        else:
            targets = []
        signature = (kind,targets)
        if self.signature==signature:
            return
        self.signature = signature
        self.kind = kind
        for button in self.buttons.values():
            self.grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons.clear()
        columns = 4 if kind=="graph" else 3
        for i,(key,name) in enumerate(targets):
            b = QPushButton(name)
            b.setMinimumWidth(0)
            b.setCheckable(True)
            b.clicked.connect(lambda _,k=key:self.jump(k))
            if kind=="graph" and isinstance(key,int):
                b.setToolTip(fine.section.itemText(fine.section.findData(key)))
            self.grid.addWidget(b,1+i//columns,i%columns)
            self.buttons[key] = b
        self.head.setVisible(bool(targets))
        self.head.raise_()
        self.arrange()

    def arrange(self):
        height = self.head.sizeHint().height() if self.buttons else 0
        if self.viewportMargins().top()!=height:
            self.setViewportMargins(0,height,0,0)
        self.head.setGeometry(0,0,self.width(),height)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.arrange()

    def highlight(self,key):
        for k,b in self.buttons.items():
            b.setChecked(k==key)

    def jump(self,key,automatic=False,scroll=True):
        doc = self.doc
        if key not in self.buttons or doc.book.items[doc.current]["kind"]!=self.kind:
            return
        host = doc.tabs.window()
        if not automatic and hasattr(host,"visibility"):
            host.visibility[-1].setChecked(True)
        if not automatic:
            doc.side.setCurrentIndex(0)
        self.highlight(key)
        panel = doc.graph_panel
        if self.kind=="layout":
            doc.sections["layout"].expand()
            target = doc.layout_tools.selector
            target.setCurrentIndex(key)
        elif isinstance(key,int):
            target = panel.details
            target.expand()
            panel.fine.section.setCurrentIndex(panel.fine.section.findData(key))
        else:
            target = getattr(panel,key)
            if key!="hybrid":
                target.expand()
        if scroll:
            self.reveal(target)

    def reveal(self,target):
        def scroll():
            if target.isVisibleTo(self.widget()):
                self.verticalScrollBar().setValue(max(0,target.mapTo(self.widget(),target.rect().topLeft()).y()-6))
        QTimer.singleShot(0,target,scroll)
