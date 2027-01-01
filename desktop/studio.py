"""Figure Studio desktop preview with local versioned P2 projects."""
import shutil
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
    QVBoxLayout, QWidget, QScrollArea,
)

from pages import Pages
from navigation import Browser,rebuild
from canvas_navigation import ZoomStrip
from PySide6.QtGui import QShortcut
from linked import linked_sample, upgrade
from grid import NewSheet
from sheet_formats import FORMATS
from uuid import uuid4
from live import LiveProject,compare
from sources_live import Sources
from chat import Chat
from ui_plugins import discover, Preferences, LABELS
import workbench

STYLE = """
QWidget {color:#263849;font: 10pt "Microsoft YaHei UI";}
QMainWindow,QToolBar,QTreeWidget,QStatusBar {background:#f4f6f8;border:0;}
QToolBar {padding:6px;spacing:4px;border-bottom:1px solid #dbe1e7;}
QToolBar QToolButton,QToolBar QPushButton {padding:5px 6px;}
QToolBar::separator {width:1px;background:#d9e1e6;margin:5px 3px;}
QToolButton,QPushButton,QComboBox {border:1px solid #dbe1e7;border-radius:5px;
    background:white;padding:5px 8px;}
QToolButton:checked,QPushButton:hover,QToolButton:hover {background:#deefeb;color:#125e54;}
QWidget#browser {background:#f4f6f8;}
QWidget#browser QToolButton {padding:2px;border:none;background:transparent;}
QWidget#browser QToolButton:hover {background:#dcece9;}
QWidget#browser QLineEdit {padding:5px;border:1px solid #dce3e7;border-radius:5px;background:white;}
QTreeWidget::item {height:27px;padding:2px;border-radius:4px;}
QTreeWidget::item:hover {background:#e7edef;}
QTreeWidget::item:selected {background:#dcece9;color:#105951;}
QSplitter::handle {background:#dce1e7;}
QTabWidget::pane,QPlainTextEdit,QTableWidget {background:white;border:1px solid #e1e5eb;}
QTabBar::tab {background:#edf0f4;padding:7px 9px;}
QTabBar::tab:selected {background:white;color:#10675c;border-top:2px solid #188477;}
QHeaderView::section {background:#f3f6f9;padding:7px;border:0;}
QLabel#heading {font-weight:bold;color:#126c62;padding:8px 2px;}
QMenu {background:white;}
QScrollArea#inspector {border:0;background:white;}
QWidget#properties {background:white;}
QWidget#properties QPushButton,QWidget#properties QComboBox {padding:4px 5px;}
QToolButton#section {border:0;border-radius:4px;background:#eff3f6;color:#294456;font-weight:bold;text-align:left;padding:5px;}
QToolButton#section:checked {background:#e5f1ee;color:#13655d;}
QToolButton#section:hover {background:#d4ebe6;}
QScrollBar:vertical {width:10px;}
QDockWidget#shapeLibrary::title {padding:7px;background:#e5f1ee;color:#125e54;font-weight:600;}
QDockWidget#shapeLibrary QScrollArea {border:0;background:#f5f8fa;}
QDockWidget#shapeLibrary QListWidget {border:1px solid #d8e2e6;border-radius:6px;background:white;}
QDockWidget#shapeLibrary QListWidget::item {padding:4px;border-bottom:1px solid #edf2f4;}
QDockWidget#shapeLibrary QListWidget::item:hover {background:#f0f7f6;}
QDockWidget#shapeLibrary QListWidget::item:selected {background:#dff0ec;color:#115b53;}
QDockWidget#shapeLibrary QPushButton {padding:4px;}
QDockWidget#shapeLibrary QPushButton#applyRecipe {background:#146e65;color:white;font-weight:600;}
QDockWidget#shapeLibrary QPushButton#applyRecipe:disabled {background:#e2e9eb;color:#617480;}
QDockWidget#shapeLibrary QPushButton#applyRecipe:hover {background:#115850;}
QMenu::item:selected {background:#deefeb;}
""" + workbench.STYLE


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


class Project(Pages):
    def __init__(self, key, offset, backend, styles=None):
        super().__init__()
        self.styles = styles
        self.key = key
        self.dirty = False
        self.folder = self.revision = self.node = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.auto = False
        self.live = None
        self.sources = None
        rows = [[["Control", "Low", "High"][i//4], str(value+offset)]
                for i,value in enumerate([10,12,11,13,14,17,15,18,21,19,23,20])]
        self.side = QTabWidget()
        self.side.tabBar().setExpanding(False)
        props = panel("")
        props.setObjectName("properties")
        self.inspector_title = props.layout().itemAt(0).widget()
        self.inspector_title.setWordWrap(True)
        self.setup_pages(props.layout())
        from property_nav import Inspector
        scroll = Inspector(self)
        scroll.setObjectName("inspector")
        scroll.setWidgetResizable(True)
        scroll.setWidget(props)
        self.side.addTab(scroll, "属性")
        self.ai_busy = False
        self.chat = Chat(self,backend)
        self.side.addTab(self.chat, "AI 助手")
        self.jump = workbench.inspector_menu(self)
        self.extra = {}
        self.draft.textChanged.connect(self.mark)
        self.populate(dict(rows=rows,error="SD",points=True,draft=""))

    def insert_mod(self, index):
        if index > 0:
            self.draft.insertPlainText("@mod/" + self.references.itemText(index) + " ")
            self.references.setCurrentIndex(0)

    def mark(self):
        self.dirty = True
        if self.live and self.live.conflict:
            self.live.flag(self.live.conflict)
            return
        if self.node:
            self.node.setText(0, self.folder.name + " *")
        if self.auto and self.folder:
            self.timer.start(3000)

    def plugin_summary(self, rows):
        filled = [row for row in rows if any(v.strip() for v in row)]
        facts = dict(project=self.key, rows=len(filled), columns=len(rows[0]),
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
        self.setWindowTitle("Figure Studio    /    P2.7  ·  科研工作台")
        self.focus_snapshot = None
        self.restore_shapes = False
        self.resize(1320, 790)
        self.setStyleSheet(STYLE)
        self.prefs = Preferences(state or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation))
        self.registry, issues = discover(Path(__file__).parent / "plugins")
        self.plugin_issues = issues + ([self.prefs.error] if self.prefs.error else [])
        directory = self.prefs.path.parent
        from style_transfer import SharedStyles
        self.styles = SharedStyles(directory)
        self.options = QSettings(str(directory/"studio.ini"), QSettings.Format.IniFormat)
        self.mod_options = QSettings(str(directory/"mod-references.ini"), QSettings.Format.IniFormat)
        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        brand = QLabel("Figure Studio  ")
        brand.setObjectName("heading")
        bar.addWidget(brand)
        self.files = QMenu("文件", self)
        file_button = QPushButton("文件")
        file_button.setMenu(self.files)
        bar.addWidget(file_button)
        for text, slot, shortcut in [
                ("新建项目 · 选择表格",self.create_with_layout,"Ctrl+N"),
                ("快速新建 Long 表、分析与图形",self.create,""), ("打开项目目录",self.open_folder,"Ctrl+O"),
                ("打开工作区目录",self.open_workspace,"Ctrl+Shift+O"), ("保存",self.save,"Ctrl+S"),
                ("另存为新项目",self.save_as,"Ctrl+Shift+S"),
                ("查看与导出历史结果",self.results_history,"Ctrl+Shift+H"),
                ("恢复历史到编辑区",self.restore,"")]:
            action = self.files.addAction(text, slot)
            if shortcut:
                action.setShortcut(shortcut)
                self.addAction(action)
        from table_import import choose_table
        self.files.addAction("导入 Excel / CSV / TSV 副本…",lambda:choose_table(self))
        from svg_ui import open_vector
        self.files.addAction("编辑独立 SVG 副本…",lambda:open_vector(self))
        self.roots = {}
        self.split = QSplitter()
        self.setCentralWidget(self.split)
        self.split.setHandleWidth(2)
        self.projects = {}
        self.workspace = Browser("工作区","查找项目",self.split)
        self.workspace.parentWidget().setObjectName("workspaceRail")
        self.objects = Browser("项目","查找对象  Ctrl+P",self.split)
        from layout_view import GraphDrag
        self.drag_graph = GraphDrag(self)
        self.nav = []
        self.zoom_strip = ZoomStrip()
        self.statusBar().addPermanentWidget(self.zoom_strip)
        extra = self.tools = QMenu("工具",self)
        bar.addSeparator()
        bar.addAction("＋ 数据表",lambda:self.active.new_sheet())
        self.source_action = extra.addAction("外部数据", self.open_source)
        from extension_dialog import install_menu
        install_menu(self,bar,bar.addAction("Analyze",lambda:self.active.analyze()),"analysis")
        from domain_analysis import Domain
        extra.addAction("领域分析",lambda:self.dialog(Domain))
        install_menu(self,bar,bar.addAction("Graph",self.open_graph),"graph")
        bar.addAction(workbench.icon("gallery"),"图型图库",self.gallery)
        for action in bar.actions():
            if action.text() in ("Analyze","Graph"):
                bar.widgetForAction(action).setObjectName("primaryTool")
        from extension_dialog import Extensions
        extra.addAction("Mod 组合",lambda:self.dialog(Extensions))
        bar.addAction("＋ Layout",lambda:self.active.manage("layout"))
        extra.addAction("项目对象", self.object_menu)
        from PySide6.QtWidgets import QSizePolicy
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        self.objects.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.objects.customContextMenuRequested.connect(self.object_context)
        self.objects.currentItemChanged.connect(self.navigate)
        import relations
        relations.install(self)
        backend = [f"{name}  ·  " + ("已检测" if shutil.which(name) else "未发现")
                   for name in ("codex", "claude")]
        self.backend = backend
        self.active = None
        for name, titles in [("课题 A", ["暴露实验","恢复实验"]), ("课题 B", ["暴露实验"]),
                             ("合成样例", ["多表关联"])]:
            group = QTreeWidgetItem(self.workspace, [name])
            for title in titles:
                key = name + "  /  " + title
                item = QTreeWidgetItem(group, [title])
                item.setData(0, Qt.ItemDataRole.UserRole, key)
                doc = Project(key, 5*len(self.projects), backend,self.styles)
                if title == "多表关联":
                    doc.populate(linked_sample())
                else:
                    doc.error.setCurrentText(self.options.value("error","SD"))
                doc.dirty = False
                self.watch(doc)
                self.projects[key] = doc
        self.workspace.expandAll()
        self.workspace.currentItemChanged.connect(self.switch)
        self.workspace.setCurrentItem(self.workspace.topLevelItem(0).child(0))
        self.split.setSizes([168,202,670,280])
        for i in range(4):
            self.split.setStretchFactor(i, int(i == 2))
            self.split.setCollapsible(i, False)
        bar.addSeparator()
        self.visibility = []
        for index, title in [(0,"工作区"), (1,"项目"), (3,"右侧栏")]:
            action = bar.addAction(title)
            action.setCheckable(True)
            action.setChecked(True)
            action.toggled.connect(lambda on, i=index: self.set_rail(i,on))
            self.visibility.append(action)
        self.install_navigation()
        self.menu = QMenu("桌面插件", self)
        extra.addSeparator()
        extra.addMenu(self.menu)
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
        for label, dialog in [("Plugin 中心",PluginCenter), ("Mod 中心",ModCenter), ("设置",Settings)]:
            extra.addAction(label, lambda checked=False, cls=dialog: self.dialog(cls))
        workbench.install(self,bar,extra)
        self.configure()
        try:
            self.set_mods(inventory(MODS, vendor_file()))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.set_mods([])
        help_button = QPushButton("快捷键")
        help_button.setStyleSheet("padding:2px 6px")
        help_button.clicked.connect(self.key_help)
        self.statusBar().addPermanentWidget(help_button)
        QShortcut("F1",self).activated.connect(self.key_help)
        self.sync_button = QPushButton()
        self.sync_button.clicked.connect(self.resolve_disk)
        self.statusBar().addPermanentWidget(self.sync_button)
        self.sync_status()
        self.statusBar().showMessage("合成样例   /   使用文件菜单新建项目或另存副本")
        from workspace_session import restore
        restore(self)
        from shape_dock import LibraryDock
        self.shape_dock = LibraryDock(self,extra)
        from workspace_controls import install
        install(self)

    def dialog(self, cls):
        window = cls(self)
        window.exec()
        window.deleteLater()

    def configure(self):
        self.focus_action.setChecked(False)
        size = str(self.options.value("font","10"))
        if size in ("9","10","11","12","14"):
            self.setStyleSheet(STYLE.replace("10pt",size+"pt"))
        for i, action in enumerate(self.visibility):
            action.setChecked(self.options.value(f"visible{i}",True,type=bool))
        for doc in self.projects.values():
            doc.backend.setCurrentIndex(int(self.options.value("cli","codex") == "claude"))
            doc.default_error = self.options.value("error","SD")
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

    def key_help(self):
        QMessageBox.information(self,"工作台快捷键",
            "工作台 · 可在工具中自定义\n"+
            "\n".join(f"{value}    {self.labels[key]}" for key,value in self.bindings.items())+"\n"
            "F2   在项目树重命名对象\n\n"
            "图形与 Layout · 先点击画布\n"
            "滚轮或 Ctrl 加减号   缩放     Ctrl+0   适应窗口\n"
            "中键或空格 + 左键拖动   平移     Esc   取消拖动\n"
            "Ctrl+Z / Ctrl+Y   撤销与重做\n"
            "Ctrl+Shift+C / V   复制与粘贴单图样式\n"
            "Layout · Ctrl 多选，Ctrl+A 全选，Alt 拖动暂停吸附\n"
            "Delete   从 Layout 移除选中分图，保留源图")

    def install_navigation(self):
        self.rail_sizes = self.options.value("rails/widths",[168,202,280])
        try:
            a,b,c = [max(115,min(620,int(v))) for v in self.rail_sizes]
        except (ValueError,TypeError):
            a,b,c = 168,202,280
        self.rail_sizes = [a,b,c]
        self.split.setSizes([a,b,max(380,self.width()-a-b-c),c])
        for i,action in enumerate(self.visibility):
            action.setToolTip(action.text()+f"    Ctrl+Alt+{i+1}")
            action.setShortcut(f"Ctrl+Alt+{i+1}")
        self.split.splitterMoved.connect(self.remember_widths)
        self.nav_shortcuts = []
        for key,fn in (("Ctrl+P",lambda:self.focus_search(1)),
                       ("Ctrl+Shift+P",lambda:self.focus_search(0)),
                       ("Ctrl+PgUp",lambda:self.active.tabs.cycle(-1)),
                       ("Ctrl+PgDown",lambda:self.active.tabs.cycle(1)),
                       ("Ctrl+W",lambda:self.active.tabs.dismiss(self.active.tabs.currentIndex())),
                       ("Ctrl+Shift+T",lambda:self.active.tabs.reopen())):
            shortcut = QShortcut(key,self)
            shortcut.activated.connect(fn)
            self.nav_shortcuts.append(shortcut)
        rename = QShortcut("F2",self.objects)
        rename.setContext(Qt.ShortcutContext.WidgetShortcut)
        rename.activated.connect(lambda:self.active.manage("rename"))

    def set_rail(self,index,on):
        if on and self.focus_snapshot:
            self.focus_snapshot[0][(0,1,3).index(index)] = True
            self.focus_action.setChecked(False)
        self.split.widget(index).setVisible(on)

    def focus_canvas(self,on):
        if on:
            dock = getattr(self,"shape_dock",None)
            self.restore_shapes = bool(dock and not dock.isHidden())
            if self.restore_shapes:
                dock.hide()
            self.focus_snapshot = ([a.isChecked() for a in self.visibility],self.split.sizes())
            for action in self.visibility:
                action.setChecked(False)
        elif self.focus_snapshot:
            states,sizes = self.focus_snapshot
            self.focus_snapshot = None
            for action,state in zip(self.visibility,states):
                action.setChecked(state)
            self.split.setSizes(sizes)
            if self.restore_shapes:
                self.shape_dock.show()
                self.restore_shapes = False

    def focus_search(self,index):
        self.focus_action.setChecked(False)
        self.visibility[index].setChecked(True)
        field = (self.workspace,self.objects)[index].search
        field.setFocus()
        field.selectAll()

    def remember_widths(self,*_):
        for n,i in enumerate((0,1,3)):
            if self.split.sizes()[i]>0:
                self.rail_sizes[n] = self.split.sizes()[i]

    def switch(self, item):
        key = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if not key:
            return
        doc = self.projects[key]
        if doc is self.active:
            return
        if self.active:
            self.active.chat.bridge.stop()
            if self.active.side.currentIndex()==1:
                doc.side.setCurrentIndex(1)
            for index, widget in [(2, doc.tabs), (3, doc.side)]:
                old = self.split.replaceWidget(index, widget)
                old.hide()
                widget.setVisible(index == 2 or self.visibility[-1].isChecked())
        else:
            self.split.addWidget(doc.tabs)
            self.split.addWidget(doc.side)
        self.active = doc
        self.setWindowTitle(f"{item.text(0)}    /    Figure Studio · P2.7")
        self.source_status()
        self.sync_status()
        self.objects.search.setToolTip("当前项目 · "+item.text(0))
        self.objects.setHeaderLabel(item.text(0))
        self.rebuild_nav(doc)
        self.statusBar().showMessage(str(key) if doc.folder else "合成样例   /   " + key)

    def source_status(self):
        sources=self.active.sources
        count=len(sources.pending) if sources else 0
        self.source_action.setText(f"外部数据 · {count} 待查" if count else "外部数据")
        if hasattr(self,"tools_button"):
            self.tools_button.setText(f"工具 · {count} 待查  ▾" if count else "工具  ▾")
            self.tools_button.setToolTip("有外部数据更新等待核对" if count else "外部数据、领域分析、插件与设置")
        self.source_action.setToolTip("只读关联磁盘项目中的 Excel、CSV 或 TSV 文件")

    def open_source(self):
        if not self.active.sources:
            QMessageBox.information(self,"外部数据","请先新建或另存为本地项目，再关联源文件。")
            return
        self.active.sources.open()

    def sync_status(self):
        if not hasattr(self,"sync_button"):
            return
        live = self.active.live
        self.sync_button.setVisible(bool(live))
        if live:
            self.sync_button.setText("⚠ 磁盘冲突 · 查看差异" if live.conflict else "实时同步 · 检查更新")
            self.sync_button.setToolTip(live.conflict or "正在监视本地项目文件")

    def resolve_disk(self):
        doc = self.active
        live = doc.live
        if not live:
            return
        live.check()
        if not live.conflict:
            self.statusBar().showMessage("已检查磁盘版本",2000)
            return
        box = QMessageBox(self)
        box.setWindowTitle("处理磁盘更新")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(live.conflict)
        try:
            data,version = live.read()
            box.setDetailedText(compare(doc.data(),data))
            reload_button = box.addButton("放弃本地并读取磁盘",QMessageBox.ButtonRole.DestructiveRole)
            reload_button.setEnabled(not doc.running() and not getattr(doc,"ai_busy",False))
        except (ValueError,OSError):
            reload_button = None
        copy = box.addButton("另存本地副本",QMessageBox.ButtonRole.ActionRole)
        cancel = box.addButton("保留现场",QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is copy:
            self.save_as()
        elif reload_button and box.clickedButton() is reload_button:
            def load():
                if live.read()[1]!=version:
                    raise ValueError("磁盘版本再次变化，请重新检查")
                live.reload()
            self.handle(load)

    def watch(self, doc):
        if hasattr(self,"compact"):
            from workspace_controls import tabs
            tabs(self,doc)
        doc.default_error = self.options.value("error","SD")
        doc.structure.connect(lambda: self.rebuild_nav(doc))
        doc.tabs.currentChanged.connect(lambda index: self.select_nav(index) if doc is self.active else None)

    def object_menu(self):
        from PySide6.QtGui import QCursor
        self.active.actions.exec(QCursor.pos())

    def object_context(self, pos):
        item = self.objects.itemAt(pos)
        if item is not None and item.parent() is not None:
            self.objects.setCurrentItem(item)
        self.active.actions.exec(self.objects.viewport().mapToGlobal(pos))

    def rebuild_nav(self, doc):
        if doc is not self.active:
            return
        rebuild(self,doc)

    def navigate(self, item):
        uid = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if uid in self.active.pages:
            self.active.tabs.setCurrentWidget(self.active.pages[uid])

    def select_nav(self, index):
        widget = self.active.tabs.widget(index)
        self.zoom_strip.show_page(widget)
        if widget and widget.object_uid in self.nodes:
            self.objects.setCurrentItem(self.nodes[widget.object_uid])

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
        self.focus_action.setChecked(False)
        self.visibility[-1].setChecked(True)
        self.active.side.setCurrentIndex(1)
        self.active.chat.connection.setChecked(False)
        sizes=self.split.sizes()
        if sizes[-1]<350:
            self.split.setSizes([*sizes[:2],max(350,sizes[2]+sizes[3]-350),350])
        self.active.draft.setFocus()

    def open_path(self, folder, expected=None):
        folder = Path(folder).resolve()
        self.workspace.search.clear()
        if folder in self.projects:
            self.workspace.setCurrentItem(self.projects[folder].node)
            return
        disk, revision, _ = load_snapshot(folder/NAME)
        if expected is not None and disk["id"]!=expected:
            raise ValueError("项目身份已变化")
        data = disk["data"]
        if folder.parent not in self.roots:
            root = QTreeWidgetItem(self.workspace, [folder.parent.name or str(folder.parent)])
            root.setToolTip(0, str(folder.parent))
            self.roots[folder.parent] = root
        root = self.roots[folder.parent]
        doc = Project(str(folder), 0, self.backend,self.styles)
        doc.populate(data)
        doc.folder, doc.revision = folder, revision
        doc.chat.attach(self.prefs.path.parent,disk["id"])
        doc.node = QTreeWidgetItem(root, [folder.name])
        doc.node.setData(0, Qt.ItemDataRole.UserRole, folder)
        doc.node.setToolTip(0, str(folder))
        doc.live = LiveProject(self,doc,disk["id"])
        doc.sources = Sources(self,doc,disk["id"])
        self.watch(doc)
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
        write_project(folder, upgrade(data), None)
        self.open_path(folder)

    def create_with_layout(self):
        dialog = NewSheet(self,"Data 1")
        dialog.setWindowTitle("新建项目 · 选择首张数据表")
        if dialog.exec():
            kind = dialog.kind.currentText()
            cols = FORMATS[kind][0].copy()
            table = dict(id=str(uuid4()),name=dialog.name.text().strip(),kind="table",
                         layout=kind,headers=cols,rows=[[""]*len(cols) for _ in range(12)])
            folder = self.choose(True)
            if folder:
                self.handle(lambda:self.new_path(folder,dict(objects=[table],draft="")))
        dialog.deleteLater()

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

    def gallery(self):
        doc = self.active
        if doc.picker.isHidden():
            return self.open_graph()
        self.visibility[-1].setChecked(True)
        doc.side.setCurrentIndex(0)
        doc.picker.click()

    def open_graph(self):
        self.visibility[-1].setChecked(True)
        self.active.side.setCurrentIndex(0)
        self.active.graph()

    def results_history(self):
        from versions import Versions
        if not self.active.folder:
            QMessageBox.information(self,"结果历史","请先将项目保存到本地目录")
            return
        self.handle(lambda:self.dialog(Versions))

    def restore(self):
        doc = self.active
        if doc.running() or doc.ai_busy:
            QMessageBox.information(self,"分析中","请在计算结束后恢复历史")
            return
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
            if doc.ai_busy:
                doc.chat.cancel()
        if any(doc.running() for doc in self.projects.values()):
            QMessageBox.information(self,"分析中","请在计算结束后退出")
            event.ignore()
            return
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
        from workspace_session import save
        self.focus_action.setChecked(False)
        save(self)
        self.shape_dock.shutdown()
        self.options.setValue("rails/widths",self.rail_sizes)
        for i,action in enumerate(self.visibility):
            self.options.setValue(f"visible{i}",action.isChecked())
        self.options.sync()
        for doc in self.projects.values():
            doc.chat.bridge.stop()
            doc.stop_renderers()
            if doc.sources:
                doc.sources.stop()
            if doc.live:
                doc.live.stop()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("FigureStudioPreview")
    win = Studio()
    win.showMaximized()
    sys.exit(app.exec())
