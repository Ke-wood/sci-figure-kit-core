"""Figure Studio desktop preview with local versioned P2 projects."""
import shutil
import csv
import io
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QSettings, QTimer
from PySide6.QtWidgets import QFileDialog, QInputDialog
from projects import NAME, Conflict, load_snapshot, read_project, write_project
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
        self.folder = self.revision = self.node = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.auto = False
        self.tabs = QTabWidget()
        self.table = QTableWidget(12, 2)
        from PySide6.QtGui import QShortcut
        QShortcut("Ctrl+V", self.table, activated=self.paste,
                  context=Qt.ShortcutContext.WidgetShortcut)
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
        note(layout, "按独立观测展示描述统计\n每组至少需要两次观测")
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

    def paste(self):
        try:
            cells = list(csv.reader(io.StringIO(QApplication.clipboard().text()), delimiter="\t", strict=True))
        except csv.Error:
            QMessageBox.warning(self.table, "未粘贴", "请复制不含表头的两列数据")
            return
        if not cells:
            return
        row, col = max(0,self.table.currentRow()), max(0,self.table.currentColumn())
        if row + len(cells) > 5000 or any(len(r) + col > 2 for r in cells):
            QMessageBox.warning(self.table, "未粘贴", "从选中位置起，最多支持两列、总计 5000 行")
            return
        self.table.blockSignals(True)
        self.table.setRowCount(max(self.table.rowCount(),row+len(cells)))
        for i, fields in enumerate(cells, row):
            for j, value in enumerate(fields, col):
                self.table.setItem(i, j, QTableWidgetItem(value))
        self.table.blockSignals(False)
        self.changed()

    def insert_mod(self, index):
        if index > 0:
            self.draft.insertPlainText("@mod/" + self.references.itemText(index) + " ")
            self.references.setCurrentIndex(0)

    def mark(self):
        self.dirty = True
        if self.node:
            self.node.setText(0, self.folder.name + " *")
        if self.auto and self.folder:
            self.timer.start(3000)

    def changed(self):
        self.mark()
        self.refresh()

    def data(self):
        return dict(rows=self.rows(), error=self.error.currentText(), points=self.points.isChecked(),
                    draft=self.draft.toPlainText())

    def rows(self):
        return [[self.table.item(i, j).text() if self.table.item(i, j) else ""
                 for j in range(2)] for i in range(self.table.rowCount())]

    def populate(self, data):
        self.table.blockSignals(True)
        self.table.setRowCount(len(data["rows"]))
        for i, row in enumerate(data["rows"]):
            for j, cell in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(cell))
        self.table.blockSignals(False)
        self.error.setCurrentText(data["error"])
        self.points.setChecked(data["points"])
        self.draft.setPlainText(data["draft"])
        self.refresh()
        self.dirty = False

    def refresh(self):
        rows = self.rows()
        error = self.error.currentText()
        self.plot.refresh(rows, error, self.points.isChecked())
        self.context.setText("@ " + self.tabs.tabText(self.tabs.currentIndex()))
        lines = [f"Group\t n\t Mean\t {error}"]
        for name, vals, mean, spread in self.plot.groups:
            lines.append(f"{name}\t {len(vals)}\t {mean:.5g}\t {spread:.5g}")
        self.results.setPlainText(self.plot.problem or "\n".join(lines))
        filled = [row for row in rows if any(v.strip() for v in row)]
        facts = dict(project=self.key, rows=len(filled), columns=2,
                     missing=sum(not v.strip() for row in filled for v in row))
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
        self.setWindowTitle("Figure Studio    /    P2.1  ·  本地项目预览")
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
        self.files = QMenu("文件", self)
        file_button = QPushButton("文件")
        file_button.setMenu(self.files)
        bar.addWidget(file_button)
        for text, slot, shortcut in [
                ("新建空白项目",self.create,"Ctrl+N"), ("打开项目目录",self.open_folder,"Ctrl+O"),
                ("打开工作区目录",self.open_workspace,"Ctrl+Shift+O"), ("保存",self.save,"Ctrl+S"),
                ("另存为新项目",self.save_as,"Ctrl+Shift+S"), ("恢复历史到编辑区",self.restore,"")]:
            action = self.files.addAction(text, slot)
            if shortcut:
                action.setShortcut(shortcut)
                self.addAction(action)
        self.roots = {}
        self.split = QSplitter()
        self.setCentralWidget(self.split)
        self.split.setHandleWidth(3)
        self.projects = {}
        self.workspace = self.tree("工作区", "本地与合成样例")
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
        self.backend = backend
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
        self.statusBar().addPermanentWidget(QLabel(" 本地项目   ·   AI 离线   "))
        self.statusBar().showMessage("合成样例   /   使用文件菜单新建项目或另存副本")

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
            doc.auto = self.options.value("autosave",False,type=bool)
            if not doc.auto:
                doc.timer.stop()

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
        self.statusBar().showMessage(str(key) if doc.folder else "合成样例   /   " + key)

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

    def open_path(self, folder):
        folder = Path(folder).resolve()
        if folder in self.projects:
            self.workspace.setCurrentItem(self.projects[folder].node)
            return
        data, revision = read_project(folder)
        if folder.parent not in self.roots:
            root = QTreeWidgetItem(self.workspace, [folder.parent.name or str(folder.parent)])
            root.setToolTip(0, str(folder.parent))
            self.roots[folder.parent] = root
        root = self.roots[folder.parent]
        doc = Project(str(folder), 0, self.backend)
        doc.populate(data)
        doc.folder, doc.revision = folder, revision
        doc.node = QTreeWidgetItem(root, [folder.name])
        doc.node.setData(0, Qt.ItemDataRole.UserRole, folder)
        doc.node.setToolTip(0, str(folder))
        doc.tabs.currentChanged.connect(self.select_nav)
        doc.auto = self.options.value("autosave",False,type=bool)
        doc.timer.timeout.connect(lambda: self.persist(doc))
        doc.backend.setCurrentIndex(int(self.options.value("cli","codex") == "claude"))
        self.projects[folder] = doc
        for key, spec in self.registry.items():
            doc.plugin(spec, key in self.prefs.enabled)
        self.set_mods(self.mod_rows)
        root.setExpanded(True)
        self.workspace.setCurrentItem(doc.node)

    def choose(self, new=False):
        name = QFileDialog.getExistingDirectory(self, "选择新建或空白目录" if new else "选择目录")
        return Path(name).resolve() if name else None

    def handle(self, operation):
        try:
            operation()
            return True
        except (ValueError, OSError, Conflict) as exc:
            QMessageBox.warning(self, "项目操作未完成", str(exc))
            return False

    def open_folder(self):
        folder = self.choose()
        if folder:
            self.handle(lambda: self.open_path(folder))

    def open_workspace(self):
        root = self.choose()
        if not root:
            return
        def load():
            folders = sorted(d for d in root.iterdir() if d.is_dir() and
                             d.resolve().parent == root and (d/NAME).is_file())
            if not folders:
                raise ValueError("此目录下没有 P2 项目子目录")
            for folder in folders:
                self.handle(lambda: self.open_path(folder))
        self.handle(load)

    def new_path(self, folder, data):
        if folder in self.projects or any(folder.iterdir()):
            raise ValueError("请选择空目录，已有文件会保留")
        write_project(folder, data, None)
        self.open_path(folder)

    def create(self):
        folder = self.choose(True)
        if folder:
            data = dict(rows=[["",""] for _ in range(12)],draft="",points=True,
                        error=self.options.value("error","SD"))
            if self.handle(lambda: self.new_path(folder,data)):
                self.active.tabs.setCurrentIndex(0)

    def save_as(self):
        doc = self.active
        folder = self.choose(True)
        if folder and self.handle(lambda: self.new_path(folder,doc.data())):
            if not doc.folder:
                doc.dirty = False

    def persist(self, doc):
        doc.timer.stop()
        if not doc.dirty:
            return True
        def write():
            doc.revision = write_project(doc.folder, doc.data(), doc.revision)
            doc.dirty = False
            doc.node.setText(0, doc.folder.name)
            if doc is self.active:
                self.statusBar().showMessage("已保存    " + str(doc.folder))
        return self.handle(write)

    def save(self):
        if self.active.folder:
            self.persist(self.active)
        else:
            self.save_as()

    def restore(self):
        doc = self.active
        if not doc.folder or doc.dirty:
            QMessageBox.information(self,"历史版本","请先保存当前项目和未保存的修改")
            return
        def choose_version():
            from datetime import datetime
            history = doc.folder/"history"
            if history.resolve() != history:
                raise ValueError("历史目录不可重定向")
            files = sorted(history.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
            if not files:
                raise ValueError("当前还没有历史版本")
            labels = [datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                      + "   ·   " + f.stem[:12] for f in files]
            label, ok = QInputDialog.getItem(self,"历史版本","选择被替换时间，恢复后请手动保存",labels,0,False)
            if ok:
                file = files[labels.index(label)]
                snapshot, digest, _ = load_snapshot(file)
                original, _, _ = load_snapshot(doc.folder/NAME)
                if digest != file.stem or snapshot["id"] != original["id"]:
                    raise ValueError("快照已被修改或不属于此项目")
                doc.populate(snapshot["data"])
                doc.mark()
                doc.timer.stop()
        self.handle(choose_version)

    def closeEvent(self, event):
        for doc in self.projects.values():
            doc.timer.stop()
        for doc in self.projects.values():
            if not doc.dirty:
                continue
            buttons = QMessageBox.StandardButton
            choice = QMessageBox.question(self, "未保存修改", f"{doc.key}\n保存数据和 AI 草稿后退出？",
                                          buttons.Save | buttons.Discard | buttons.Cancel, buttons.Cancel)
            if choice == buttons.Save:
                if doc.folder:
                    if self.persist(doc):
                        continue
                else:
                    folder = self.choose(True)
                    def save_sample():
                        if any(folder.iterdir()):
                            raise ValueError("请选择空目录")
                        write_project(folder, doc.data(), None)
                    if folder and self.handle(save_sample):
                        doc.dirty = False
                        continue
            if choice != buttons.Discard:
                for pending in self.projects.values():
                    if pending.auto and pending.dirty and pending.folder:
                        pending.timer.start(3000)
                event.ignore()
                return
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("FigureStudioPreview")
    win = Studio()
    win.showMaximized()
    sys.exit(app.exec())
