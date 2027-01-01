"""Workbench chrome. Navigation and commands reuse the live document and actions."""
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtGui import QIcon,QPixmap,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLineEdit,QListWidget,QListWidgetItem,
    QToolButton,QMenu)

PATHS = {
    "table":"M3 4h18v16H3z M3 9h18 M3 14h18 M10 9v11",
    "analysis":"M18 4H6l8 8-8 8h12",
    "graph":"M3 3v18h18 M8 16v-5 M13 16V5 M18 16V9",
    "layout":"M3 4h7v16H3z M14 4h7v6h-7z M14 14h7v6h-7z",
    "work":"M2 6h8l2 2h10v12H2z M4 3h7",
    "left":"M3 4h18v16H3z M10 4v16",
    "right":"M3 4h18v16H3z M14 4v16",
    "focus":"M3 9V4h6 M15 4h6v5 M3 15v5h6 M15 20h6v-5",
    "search":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
    "assistant":"M11 2q0 9 9 10-9 1-9 10-1-9-9-10 9-1 9-10z M19 2v5 M16.5 4.5h5",
    "gallery":"M3 4h7v6H3z M14 4h7v6h-7z M3 14h7v6H3z M14 14h7v6h-7z",
    "jump":"M4 6h16 M4 12h16 M4 18h16 M9 4v4 M15 10v4 M7 16v4",
}
COLORS = dict(table="#4177aa",analysis="#8662c7",graph="#108677",layout="#bd732e")


def icon(key):
    color = COLORS.get(key,"#2c6765")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
           f'<path fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
           f'stroke-linejoin="round" d="{PATHS[key]}"/></svg>')
    pix = QPixmap()
    pix.loadFromData(svg.encode(),"SVG")
    return QIcon(pix)


def inspector_menu(doc):
    from inspector import Section
    btn = QToolButton()
    btn.setText("定位")
    btn.setObjectName("jump")
    btn.setIcon(icon("jump"))
    btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    btn.setToolTip("直接定位当前对象的属性分区")
    menu = QMenu(btn)
    btn.setMenu(menu)
    scroll = doc.side.widget(0)
    def go(section):
        doc.side.setCurrentIndex(0)
        section.expand()
        def position():
            y = section.mapTo(scroll.widget(),section.rect().topLeft()).y()
            scroll.verticalScrollBar().setValue(max(0,y-6))
        QTimer.singleShot(0,scroll,position)
    def refresh():
        menu.clear()
        for section in scroll.widget().findChildren(Section):
            if section.isVisibleTo(scroll.widget()):
                menu.addAction(section.header.text(),lambda checked=False,s=section:go(s))
        if menu.isEmpty():
            menu.addAction("暂无属性分区").setEnabled(False)
    menu.aboutToShow.connect(refresh)
    doc.side.setCornerWidget(btn)
    doc.side.currentChanged.connect(lambda i:btn.setVisible(i==0))
    return btn


class Commands(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("快速查找 · 命令和当前项目")
        self.resize(530,450)
        box = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("查找命令、数据表、分析结果、图形或 Layout")
        box.addWidget(self.search)
        self.listing = QListWidget()
        box.addWidget(self.listing)
        self.targets = []
        for action in host.quick_actions:
            if action.text() and action.isVisible() and action.isEnabled() and not action.isSeparator():
                shortcut = action.shortcut().toString()
                label = action.text()+("    "+shortcut if shortcut else "")
                self.add("命令",label,action.trigger,"search")
        for uid,item in host.active.book.items.items():
            kind = item["kind"]
            self.add(dict(table="数据表",analysis="分析",graph="图形",layout="Layout").get(kind,"分析"),
                     item["name"],lambda k=uid:self.open_object(k),kind if kind in COLORS else "analysis")
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.select)
        self.listing.itemActivated.connect(self.select)
        self.listing.itemClicked.connect(self.select)
        self.selected = None
        self.filter("")
        for key,step in (("Down",1),("Up",-1)):
            shortcut = QShortcut(key,self.search)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(lambda n=step:self.move(n))

    def add(self,category,name,fn,key):
        item = QListWidgetItem(icon(key),category+"     "+name,self.listing)
        item.setToolTip(name)
        self.targets.append((item,fn))

    def open_object(self,key):
        self.host.active.tabs.setCurrentWidget(self.host.active.pages[key])

    def filter(self,text):
        self.visible = []
        for i,(item,_) in enumerate(self.targets):
            show = all(word in item.text().casefold() for word in text.casefold().split())
            item.setHidden(not show)
            if show:
                self.visible.append(i)
        self.listing.setCurrentRow(self.visible[0] if self.visible else -1)

    def move(self,n):
        if self.visible:
            i = self.listing.currentRow()
            index = self.visible.index(i) if i in self.visible else 0
            self.listing.setCurrentRow(self.visible[(index+n)%len(self.visible)])

    def select(self,*args):
        i = self.listing.currentRow()
        if i in self.visible:
            self.selected = self.targets[i][1]
            self.accept()


def launch(host):
    dlg = Commands(host)
    if dlg.exec() and dlg.selected:
        dlg.selected()
    dlg.deleteLater()


def install(host,bar,extra):
    bar.setIconSize(QSize(17,17))
    bar.setObjectName("commandBar")
    for action,key in zip(host.visibility,("work","left","right")):
        action.setIcon(icon(key))
        bar.widgetForAction(action).setAccessibleName(action.text())
    host.focus_action = bar.addAction(icon("focus"),"专注画布")
    host.focus_action.setCheckable(True)
    host.focus_action.setShortcut("F11")
    host.focus_action.setToolTip("专注画布 / 恢复分栏    F11")
    host.focus_action.toggled.connect(host.focus_canvas)
    bar.addSeparator()
    more = host.tools_button = QToolButton()
    more.setObjectName("toolsMenu")
    more.setText("工具  ▾")
    more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    more.setMenu(extra)
    bar.addWidget(more)
    host.source_status()
    query = bar.addAction(icon("search"),"查找",lambda:launch(host))
    host.query_action = query
    query.setShortcut("Ctrl+K")
    query.setToolTip("查找命令与项目对象    Ctrl+K")
    ai = bar.addAction(icon("assistant"),"AI 助手",host.show_ai)
    bar.widgetForAction(ai).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    host.quick_actions = [*host.files.actions(),*extra.actions(),*host.commands.values(),
                          *[a for a in bar.actions() if a!=query and a.text()]]
    host.quick_actions = [a for a in host.quick_actions if not a.menu()]


STYLE = """
QTableWidget#dataGrid {alternate-background-color:#f6fafc;gridline-color:#dce5ec;selection-background-color:#c7e9e5;selection-color:#103b42;}
QTableWidget#dataGrid QHeaderView::section:horizontal {background:#e7f3f1;color:#165952;font-weight:600;border-right:1px solid #d4e5e3;}
QTableWidget#dataGrid QHeaderView::section:vertical {color:#526778;background:#eef3f7;}
QTableWidget#dataGrid::item:focus {border:1px solid #168678;}
QWidget#propertyNav {background:#f3f7fa;border-bottom:1px solid #dfe6ed;}
QWidget#propertyNav QPushButton {padding:4px 2px;border:1px solid #dee6ed;border-radius:4px;}
QPushButton#nativeDirect:checked, QWidget#propertyNav QPushButton:checked {background:#146e65;color:white;border-color:#146e65;}
QFrame#canvasPalette {background:#21364a;border:1px solid #465f71;border-radius:7px;}
QFrame#canvasPalette QToolButton {background:transparent;color:white;border:none;padding:5px 7px;}
QFrame#canvasPalette QToolButton:hover {background:#396079;}
QFrame#canvasPalette QToolButton::menu-indicator {width:0;height:0;}
QToolBar#commandBar { background:#ffffff; padding:7px 9px; spacing:4px; }
QToolBar#commandBar QToolButton, QToolBar#commandBar QPushButton { border:1px solid transparent; padding:6px 7px; }
QToolBar#commandBar QToolButton:hover, QToolBar#commandBar QPushButton:hover { background:#eff5f5; }
QToolBar#commandBar QToolButton:checked { background:#e1f2ef; border-color:#cce7e2; }
QToolBar#commandBar QToolButton::menu-button {width:15px;}
QToolButton#toolsMenu::menu-indicator,QToolButton#jump::menu-indicator {width:0;height:0;}
QToolBar#commandBar QToolButton#primaryTool {background:#eef6f5; color:#135c57; padding-right:16px; font-weight:bold;}
QToolBar#commandBar QToolButton#primaryTool:hover {background:#d2eae5;}
QWidget#workspaceRail, QWidget#workspaceRail QTreeWidget {background:#223449;color:#e1e9f3;}
QWidget#workspaceRail QLabel, QWidget#workspaceRail QToolButton {color:#e3edf5;}
QWidget#workspaceRail QToolButton {border:none;padding:2px;background:transparent;}
QWidget#workspaceRail QToolButton:hover {background:#445970;}
QWidget#workspaceRail QLineEdit {background:#31465e;border:1px solid #475c72;color:white;border-radius:5px;padding:6px;}
QWidget#workspaceRail QTreeWidget::item:hover {background:#354b62;}
QWidget#workspaceRail QTreeWidget::item:selected {background:#42617a;color:white;}
QWidget#browser,QWidget#browser QTreeWidget {background:#f4f7fa;}
QTreeWidget::item {height:30px;padding:2px;border-radius:5px;}
QStatusBar {background:#f5f8fa;color:#395164;border-top:1px solid #dce5ea;}
QStatusBar::item {border:none;}
QWidget#properties QLineEdit:focus,QWidget#properties QComboBox:focus,
QWidget#properties QSpinBox:focus,QWidget#properties QDoubleSpinBox:focus,
QDockWidget#shapeLibrary QLineEdit:focus {border:1px solid #188477;background:#f7fffd;}
QSplitter::handle:hover,QMainWindow::separator:hover {background:#78b6ae;}
QToolButton#section:checked {border-left:3px solid #188477;padding-left:6px;}
QTabBar::tab {padding:7px 10px;background:#edf2f6;border-top:2px solid transparent;}
QTabBar::tab:hover {background:#e1e9ef;}
QTabBar::tab:selected {background:white;color:#105c57;border-top:2px solid #198d7f;}
QWidget#assistant {background:#f7fafb;}
QWidget#assistant QPushButton {padding:5px 6px;}
QWidget#assistant QPlainTextEdit {background:white;border-radius:7px;padding:6px;}
QWidget#assistant QPushButton#send {background:#137668;color:white;border:1px solid #137668;}
QWidget#assistant QPushButton#send:hover {background:#0c6056;}
QWidget#assistant QPushButton:checked {background:#dcefea;color:#105951;}
QListWidget::item {padding:7px;}
QListWidget::item:selected {color:#125d56;background:#deefea;}
QPushButton:disabled,QToolButton:disabled {color:#8898a5;}
QMenu::item {padding:6px 24px;}
QMenu::item:disabled {color:#8898a5;}
QMenu::item:selected {background:#deefeb;}
"""
