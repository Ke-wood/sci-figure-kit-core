"""One optional personal library follows the active document and graph."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QDockWidget,QScrollArea,QLabel


class LibraryDock(QDockWidget):
    def __init__(self,host,menu):
        super().__init__("个人图型库",host)
        self.host = host
        self.setObjectName("shapeLibrary")
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea|Qt.DockWidgetArea.RightDockWidgetArea)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(285)
        self.setWidget(self.scroll)
        self.dialog = None
        self.hide()
        area = Qt.DockWidgetArea.LeftDockWidgetArea if host.options.value("shapes/area")=="left" else Qt.DockWidgetArea.RightDockWidgetArea
        host.addDockWidget(area,self)
        menu.addAction(self.toggleViewAction())
        self.tick = QTimer(self,interval=240)
        self.tick.timeout.connect(self.sync)
        self.visibilityChanged.connect(self.visible)
        if host.options.value("shapes/open",False,type=bool):
            self.show()

    def visible(self,on):
        if on:
            self.tick.start()
            self.sync()
        else:
            self.tick.stop()
            self.release()

    def release(self):
        if self.dialog:
            d,self.dialog = self.dialog,None
            d.reject()
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()

    def sync(self):
        doc = self.host.active
        panel = doc.graph_panel if doc else None
        ok = (doc and doc.book.items.get(doc.current,{}).get("kind")=="graph" and
              panel.layers.names and panel.isEnabled() and doc.tabs.currentWidget() is doc.plot)
        if self.dialog and (not ok or self.dialog.isHidden() or self.dialog.worker.current() is None):
            self.release()
        if not ok and self.scroll.widget() is None:
            note = QLabel("打开分组图以预览个人图型。")
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.scroll.setWidget(note)
        if ok and not self.dialog:
            from shape_ui import Templates
            previous = getattr(panel.styles,"shape_dialog",None)
            if previous:
                previous.close()
            self.release()
            self.dialog = Templates(panel,self.host)
            self.scroll.setWidget(self.dialog)
            self.dialog.show()

    def shutdown(self):
        opts = self.host.options
        opts.setValue("shapes/open",not self.isHidden())
        left = self.host.dockWidgetArea(self)==Qt.DockWidgetArea.LeftDockWidgetArea
        opts.setValue("shapes/area","left" if left else "right")
        self.tick.stop()
        self.release()
