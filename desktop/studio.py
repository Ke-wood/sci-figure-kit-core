"""Figure Studio P2.0 interactive prototype. Project edits live only in memory."""
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QSettings
from centers import Settings, PluginCenter, ModCenter, MODS, inventory, vendor_file
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QHeaderView, QLabel, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QToolBar, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from preview import Preview
from ui_plugins import discover, Preferences, LABELS

STYLE = """
QWidget {color:#263849;font: 10pt "Microsoft YaHei UI";}
QMainWindow,QToolBar,QTreeWidget,QStatusBar {background:#f4f6f8;border:0;}
QToolBar {padding:7px;spacing:6px;border-bottom:1px solid #dbe1e7;}
QToolButton,QPushButton,QComboBox {border:1px solid #dbe1e7;border-radius:5px;
    background:white;padding:5px 8px;}
QToolButton:checked,QPushButton:hover,QToolButton:hover {background:#deefeb;color:#125e54;}
QTreeWidget::item {height:32px;padding:2px;border-radius:5px;}
QTreeWidget::item:selected {background:#dcece9;color:#105951;}
QSplitter::handle {background:#dce1e7;}
QTabWidget::pane,QPlainTextEdit,QTableWidget {background:white;border:1px solid #e1e5eb;}
QTabBar::tab {background:#edf0f4;padding:9px 12px;}
QTabBar::tab:selected {background:white;color:#10675c;border-top:2px solid #188477;}
QHeaderView::section {background:#f3f6f9;padding:7px;border:0;}
QLabel#heading {font-weight:bold;color:#126c62;padding:8px 2px;}
QMenu {background:white;}
QMenu::item:selected {background:#deefeb;}
"""


def panel(title):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    label = QLabel(title)
    label.setObjectName("heading")
    label.setTextFormat(Qt.TextFormat.PlainText)
    layout.addWidget(label)
    return widget


def note(layout, text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label


class Project(QWidget):
    def __init__(self, key, offset, backend):
        super().__init__()
        self.key = key
        self.dirty = False
        self.tabs = QTabWidget()
        self.table = QTableWidget(12, 2)
        self.table.setHorizontalHeaderLabels(["Group", "Response (a.u.)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for i, value in enumerate([10, 12, 11, 13, 14, 17, 15, 18, 21, 19, 23, 20]):
            self.table.setItem(i, 0, QTableWidgetItem(["Control", "Low", "High"][i//4]))
            self.table.setItem(i, 1, QTableWidgetItem(str(value + offset)))
        self.plot = Preview()
        self.tabs.addTab(self.table, "Data 1")
        self.tabs.addTab(self.plot, "Graph 1")
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        self.tabs.addTab(self.results, "Summary")
        self.tabs.setCurrentIndex(1)
        self.side = QTabWidget()
        self.side.tabBar().setExpanding(False)
        props = panel("Graph 1   /   点区间图")
        layout = props.layout()
        note(layout, "误差类型")
        self.error = QComboBox()
        self.error.addItems(["SD", "SEM"])
        layout.addWidget(self.error)
        self.points = QCheckBox("显示原始观测")
        self.points.setChecked(True)
        layout.addWidget(self.points)
        note(layout, "合成数据 · 每行独立\n仅演示描述统计")
        layout.addStretch()
        self.side.addTab(props, "属性")
        ai = panel("AI 助手  /  本地草稿")
        layout = ai.layout()
        self.backend = QComboBox()
        self.backend.addItems(backend)
        layout.addWidget(self.backend)
        note(layout, key)
        self.context = note(layout, "")
        self.draft = QPlainTextEdit()
        self.draft.setPlaceholderText("记录想对当前项目做的修改…")
        self.references = QComboBox()
        self.references.activated.connect(self.insert_mod)
        layout.addWidget(self.references)
        layout.addWidget(self.draft)
        note(layout, "未连接模型，不发送数据。\n切换项目会保留各自草稿。")
        self.side.addTab(ai, "AI 助手")
        self.extra = {}
        self.table.itemChanged.connect(self.changed)
        self.error.currentIndexChanged.connect(self.changed)
        self.points.toggled.connect(self.changed)
        self.draft.textChanged.connect(self.mark)
        self.tabs.currentChanged.connect(self.refresh)
        self.refresh()

    def insert_mod(self, index):
        if index > 0:
            self.draft.insertPlainText("@mod/" + self.references.itemText(index) + " ")
            self.references.setCurrentIndex(0)

    def mark(self):
        self.dirty = True

    def changed(self):
        self.mark()
        self.refresh()

    def refresh(self):
        rows = [[self.table.item(i, j).text() if self.table.item(i, j) else ""
                 for j in range(2)] for i in range(self.table.rowCount())]
        error = self.error.currentText()
        self.plot.refresh(rows, error, self.points.isChecked())
        self.context.setText("@ " + self.tabs.tabText(self.tabs.currentIndex()))
        lines = [f"Group\t n\t Mean\t {error}"]
        for name, vals, mean, spread in self.plot.groups:
            lines.append(f"{name}\t {len(vals)}\t {mean:.5g}\t {spread:.5g}")
        self.results.setPlainText(self.plot.problem or "\n".join(lines))
        facts = dict(project=self.key, rows=len(rows), columns=2,
                     missing=sum(not v.strip() for row in rows for v in row))
        for spec, label in self.extra.values():
            label.setText("\n\n".join(f"{LABELS[k]}    {facts[k]}" for k in spec["fields"]))

    def plugin(self, spec, on):
        key = spec["id"]
        if on and key not in self.extra:
            box = panel(spec["title"])
            self.extra[key] = (spec, note(box.layout(), ""))
            box.layout().addStretch()
            self.side.addTab(box, spec["title"])
            self.refresh()
        elif not on and key in self.extra:
            box = self.extra.pop(key)[1].parentWidget()
            self.side.removeTab(self.side.indexOf(box))
            box.deleteLater()


class Studio(QMainWindow):
    def __init__(self, state=None):
        super().__init__()
        self.setWindowTitle("Figure Studio    /    P2.0  ·  交互原型")
        self.resize(1320, 790)
        self.setStyleSheet(STYLE)
        self.prefs = Preferences(state or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation))
        self.registry, issues = discover(Path(__file__).parent / "plugins")
        self.plugin_issues = issues + ([self.prefs.error] if self.prefs.error else [])
        directory = self.prefs.path.parent
        self.options = QSettings(str(directory/"studio.ini"), QSettings.Format.IniFormat)
        self.mod_options = QSettings(str(directory/"mod-references.ini"), QSettings.Format.IniFormat)
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        brand = QLabel("  Figure Studio    ")
        brand.setObjectName("heading")
        bar.addWidget(brand)
        self.split = QSplitter()
        self.setCentralWidget(self.split)
        self.split.setHandleWidth(3)
        self.projects = {}
        self.workspace = self.tree("工作区", "实验室")
        self.objects = self.tree("项目", "导航")
        self.nav = []
        for section, title, index in [("Data Tables","Data 1",0), ("Graphs","Graph 1",1),
                                      ("Analyses","Summary",2)]:
            group = QTreeWidgetItem(self.objects, [section])
            node = QTreeWidgetItem(group, [title])
            node.setData(0, Qt.ItemDataRole.UserRole, index)
            self.nav.append(node)
        self.objects.expandAll()
        self.objects.currentItemChanged.connect(self.navigate)
        backend = [f"{name}  ·  " + ("已检测" if shutil.which(name) else "未发现")
                   for name in ("codex", "claude")]
        self.active = None
        for name, titles in [("课题 A", ["暴露实验","恢复实验"]), ("课题 B", ["暴露实验"])]:
            group = QTreeWidgetItem(self.workspace, [name])
            for title in titles:
                key = name + "  /  " + title
                item = QTreeWidgetItem(group, [title])
                item.setData(0, Qt.ItemDataRole.UserRole, key)
                doc = Project(key, 5*len(self.projects), backend)
                doc.error.setCurrentText(self.options.value("error","SD"))
                doc.dirty = False
                doc.tabs.currentChanged.connect(self.select_nav)
                self.projects[key] = doc
        self.workspace.expandAll()
        self.workspace.currentItemChanged.connect(self.switch)
        self.workspace.setCurrentItem(self.workspace.topLevelItem(0).child(0))
        self.split.setSizes([170, 166, 690, 268])
        for i in range(4):
            self.split.setStretchFactor(i, int(i == 2))
            self.split.setCollapsible(i, False)
        self.visibility = []
        for index, title in [(0,"工作区"), (1,"项目"), (3,"右侧栏")]:
            action = bar.addAction(title)
            action.setCheckable(True)
            action.setChecked(True)
            action.toggled.connect(lambda on, i=index: self.split.widget(i).setVisible(on))
            self.visibility.append(action)
        self.menu = QMenu("桌面插件", self)
        button = QPushButton("桌面插件")
        button.setMenu(self.menu)
        bar.addWidget(button)
        self.commands = {}
        self.toggles = {}
        for key, spec in self.registry.items():
            toggle = self.menu.addAction(spec["title"])
            self.toggles[key] = toggle
            toggle.setCheckable(True)
            toggle.setChecked(key in self.prefs.enabled)
            toggle.triggered.connect(lambda on, k=key, a=toggle: self.toggle(k,on,a))
            command = self.menu.addAction(spec["command"])
            command.triggered.connect(lambda checked=False, k=key: self.open_plugin(k))
            self.commands[key] = command
            self.apply_plugin(key, toggle.isChecked())
        for issue in issues + ([self.prefs.error] if self.prefs.error else []):
            self.menu.addAction(issue).setEnabled(False)
        bar.addSeparator()
        for label, dialog in [("Plugin 中心",PluginCenter), ("Mod 中心",ModCenter), ("设置",Settings)]:
            bar.addAction(label, lambda checked=False, cls=dialog: self.dialog(cls))
        bar.addAction("AI 助手", self.show_ai)
        self.configure()
        try:
            self.set_mods(inventory(MODS, vendor_file()))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.set_mods([])
        self.statusBar().addPermanentWidget(QLabel(" 合成数据   ·   仅本次会话   ·   离线预览   "))

    def dialog(self, cls):
        window = cls(self)
        window.exec()
        window.deleteLater()

    def configure(self):
        size = str(self.options.value("font","10"))
        if size in ("9","10","11","12","14"):
            self.setStyleSheet(STYLE.replace("10pt",size+"pt"))
        for i, action in enumerate(self.visibility):
            action.setChecked(self.options.value(f"visible{i}",True,type=bool))
        for doc in self.projects.values():
            doc.backend.setCurrentIndex(int(self.options.value("cli","codex") == "claude"))

    def set_mods(self, rows):
        self.mod_rows = rows
        names = [mid for mid, status, _, _ in rows
                 if status == "已装载" and self.mod_options.value(mid, True, type=bool)]
        for doc in self.projects.values():
            doc.references.clear()
            doc.references.addItems(["引用科研 Mod…", *names])

    def tree(self, name, heading):
        box = panel(name)
        view = QTreeWidget()
        view.setHeaderLabel(heading)
        view.setIndentation(13)
        box.layout().addWidget(view)
        self.split.addWidget(box)
        return view

    def switch(self, item):
        key = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not key:
            return
        doc = self.projects[key]
        if doc is self.active:
            return
        if self.active:
            for index, widget in [(2, doc.tabs), (3, doc.side)]:
                old = self.split.replaceWidget(index, widget)
                old.hide()
                widget.setVisible(index == 2 or self.visibility[-1].isChecked())
        else:
            self.split.addWidget(doc.tabs)
            self.split.addWidget(doc.side)
        self.active = doc
        self.objects.setHeaderLabel(item.text(0))
        self.select_nav(doc.tabs.currentIndex())
        self.statusBar().showMessage(key)

    def navigate(self, item):
        index = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if index is not None:
            self.active.tabs.setCurrentIndex(index)

    def select_nav(self, index):
        self.objects.setCurrentItem(self.nav[index])

    def toggle(self, key, on, action):
        try:
            self.prefs.toggle(key, on)
        except OSError as exc:
            action.setChecked(not on)
            QMessageBox.warning(self, "插件配置未写入", str(exc))
            return
        self.apply_plugin(key, on)
        if on:
            self.open_plugin(key)

    def apply_plugin(self, key, on):
        self.commands[key].setVisible(on)
        for doc in self.projects.values():
            doc.plugin(self.registry[key], on)

    def open_plugin(self, key):
        self.visibility[-1].setChecked(True)
        self.active.side.setCurrentWidget(self.active.extra[key][1].parentWidget())

    def show_ai(self):
        self.visibility[-1].setChecked(True)
        self.active.side.setCurrentIndex(1)

    def closeEvent(self, event):
        if any(doc.dirty for doc in self.projects.values()):
            if QMessageBox.question(self, "结束体验", "退出会丢弃本次样例修改和 AI 草稿，确定退出？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("FigureStudioPreview")
    win = Studio()
    win.showMaximized()
    sys.exit(app.exec())
