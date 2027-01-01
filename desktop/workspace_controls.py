"""Local UI preferences, never part of a scientific project or its undo stack."""
import json
from PySide6.QtCore import Qt,QSettings
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import (QDialog,QFormLayout,QVBoxLayout,QHBoxLayout,QCheckBox,QComboBox,
    QSpinBox,QLabel,QPushButton,QKeySequenceEdit,QTabWidget,QWidget,QScrollArea,QMessageBox)
from shortcut_map import validate

RESERVED = ("Ctrl+A","Ctrl+C","Ctrl+X","Ctrl+V","Ctrl+Z","Ctrl+Y","Ctrl+Shift+Z",
            "Ctrl+Shift+C","Ctrl+Shift+V","Ctrl+0","Ctrl++","Ctrl+=","Ctrl+-",
            "Ctrl+Return","Ctrl+Enter","Ctrl+F","Ctrl+G","Ctrl+D","Ctrl+R",
            "Ctrl+Tab","Ctrl+Shift+Tab","Alt+F4","Ctrl+Backspace","Ctrl+Delete","F1","F2")
PRESETS = {
    "标准":([168,202,300],[True,True,True],False,False),
    "紧凑双栏":([132,167,276],[True,True,True],True,False),
    "宽画布":([168,190,290],[False,True,False],True,False),
    "作图与属性":([165,190,355],[False,True,True],True,True),
}


def config(value):
    widths,shown,compact,bottom = value
    if (not isinstance(widths,list) or len(widths)!=3 or any(type(v)!=int or not 115<=v<=620 for v in widths)
            or not isinstance(shown,list) or len(shown)!=3 or any(type(v)!=bool for v in [*shown,compact,bottom])):
        raise ValueError("工作区布局无效")
    return widths,shown,compact,bottom


def tabs(host,doc):
    tab = doc.tabs
    tab.setUsesScrollButtons(True)
    tab.setTabPosition(QTabWidget.TabPosition.South if host.bottom else QTabWidget.TabPosition.North)
    tab.tabBar().setStyleSheet("QTabBar::tab{padding:4px 5px;max-width:132px;}" if host.compact else "")
    tab.setElideMode(Qt.TextElideMode.ElideMiddle if host.compact else Qt.TextElideMode.ElideRight)


def apply_layout(host,value):
    widths,shown,host.compact,host.bottom = config(value)
    host.focus_action.setChecked(False)
    for action,on in zip(host.visibility,shown):
        action.setChecked(on)
    host.rail_sizes = widths.copy()
    a,b,c = widths
    size = max(340,host.split.width()-sum(w for w,on in zip(widths,shown) if on)-6)
    host.split.setSizes([a,b,size,c])
    for doc in host.projects.values():
        tabs(host,doc)
    for browser in (host.workspace,host.objects):
        browser.setIndentation(10 if host.compact else 13)
        browser.setStyleSheet("QTreeWidget::item{height:23px;padding:1px;}" if host.compact else "")


def mapping(host,overrides):
    return validate(host.defaults,overrides,RESERVED)


def assign(host,keys):
    host.bindings = keys
    for id_,obj in host.targets.items():
        if isinstance(obj,QShortcut):
            obj.setKey(QKeySequence(keys[id_]))
        else:
            obj.setShortcut(QKeySequence(keys[id_]))
            obj.setToolTip(host.labels[id_]+"    "+keys[id_])
    host.objects.search.setPlaceholderText("查找对象  "+keys["objects"])
    host.workspace.search.setPlaceholderText("查找项目")
    host.workspace.search.setToolTip("查找项目    "+keys["workspace"])


def install(host):
    host.targets = {}
    host.labels = {}
    host.defaults = {}
    def register(key,title,obj):
        host.targets[key] = obj
        host.labels[key] = title
        seq = obj.key() if isinstance(obj,QShortcut) else obj.shortcut()
        host.defaults[key] = seq.toString(QKeySequence.SequenceFormat.PortableText)
    for a in host.files.actions():
        if not a.shortcut().isEmpty():
            register("file."+a.shortcut().toString(),a.text(),a)
    for name,a in zip(("work","project","side"),host.visibility):
        register(name,"切换"+a.text(),a)
    register("focus","专注画布",host.focus_action)
    register("command","查找命令或对象",host.query_action)
    for key,title,shortcut in zip(("objects","workspace","prev","next","close","reopen"),
            ("查找对象","查找项目","上一个标签","下一个标签","收起标签","重开标签"),host.nav_shortcuts):
        register(key,title,shortcut)
    try:
        keys = mapping(host,json.loads(host.options.value("keyboard/map","{}")))
    except (ValueError,TypeError,RecursionError):
        keys = host.defaults.copy()
    assign(host,keys)
    host.compact = host.options.value("rails/compact",False,type=bool)
    host.bottom = host.options.value("rails/bottom",False,type=bool)
    apply_layout(host,(host.rail_sizes,[a.isChecked() for a in host.visibility],host.compact,host.bottom))
    host.profiles = {}
    try:
        raw = json.loads(host.options.value("rails/profiles","{}"))
        if isinstance(raw,dict):
            for name,val in raw.items():
                if name and len(name)<=48 and name not in PRESETS:
                    host.profiles[name] = config(val)
    except (TypeError,ValueError,RecursionError):
        pass
    action = host.tools.addAction("工作区布局与快捷键…",lambda:host.dialog(Preferences))
    host.quick_actions.append(action)


class Preferences(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("工作区布局与快捷键")
        self.resize(520,565)
        main = QVBoxLayout(self)
        pages = self.pages = QTabWidget()
        main.addWidget(pages)
        pane = QWidget()
        pages.addTab(pane,"工作区布局")
        form = QFormLayout(pane)
        self.names = QComboBox()
        self.names.setEditable(True)
        self.names.lineEdit().setMaxLength(48)
        self.names.addItems([*PRESETS,*host.profiles])
        self.names.setCurrentIndex(-1)
        self.names.lineEdit().setPlaceholderText("选择预设，或输入新布局名称")
        form.addRow("布局",self.names)
        self.widths,self.checks = [],[]
        for action in host.visibility:
            check = QCheckBox(action.text())
            width = QSpinBox()
            width.setRange(115,620)
            width.setSuffix(" px")
            self.widths.append(width)
            self.checks.append(check)
            form.addRow(check,width)
        self.small = QCheckBox("紧凑侧栏和标签页")
        self.bottom = QCheckBox("标签页放在画布下方")
        form.addRow(self.small)
        form.addRow(self.bottom)
        self.store = QCheckBox("同时保存为命名布局")
        form.addRow(self.store)
        self.names.activated.connect(self.load)
        self.names.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.fill((host.rail_sizes,host.focus_snapshot[0] if host.focus_snapshot else
                   [a.isChecked() for a in host.visibility],host.compact,host.bottom))
        note = QLabel("可单独隐藏任一侧栏。窗口较窄时优先保留画布的可用宽度。保存布局不会修改项目数据。")
        note.setWordWrap(True)
        form.addRow(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        pages.addTab(scroll,"快捷键")
        container = QWidget()
        scroll.setWidget(container)
        rows = QFormLayout(container)
        self.edits = {}
        for key,value in host.bindings.items():
            edit = QKeySequenceEdit(QKeySequence(value))
            edit.setMaximumSequenceLength(1)
            rows.addRow(host.labels[key],edit)
            self.edits[key] = edit
        defaults = QPushButton("恢复默认快捷键")
        defaults.clicked.connect(self.reset)
        rows.addRow(defaults)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        main.addWidget(self.note)
        actions = QHBoxLayout()
        actions.addStretch()
        for label,fn in (("取消",self.reject),("保存并应用",self.accept)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            actions.addWidget(button)
        main.addLayout(actions)

    def reset(self):
        for key,edit in self.edits.items():
            edit.setKeySequence(QKeySequence(self.host.defaults[key]))

    def load(self,*_):
        name = self.names.currentText()
        value = {**PRESETS,**self.host.profiles}.get(name)
        if value:
            self.fill(value)

    def fill(self,value):
        widths,shown,compact,bottom = value
        for i,spin in enumerate(self.widths):
            spin.setValue(widths[i])
            self.checks[i].setChecked(shown[i])
        self.small.setChecked(compact)
        self.bottom.setChecked(bottom)

    def accept(self):
        host = self.host
        values = ([s.value() for s in self.widths],[c.isChecked() for c in self.checks],
                  self.small.isChecked(),self.bottom.isChecked())
        try:
            keys = mapping(host,{k:e.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                                  for k,e in self.edits.items()})
        except ValueError as exc:
            self.pages.setCurrentIndex(1)
            self.note.setText("快捷键无效、重复或已保留，请修改后重试。 "+str(exc))
            return
        profiles = host.profiles.copy()
        if self.store.isChecked():
            name = self.names.currentText().strip()
            if not name or name in PRESETS:
                self.pages.setCurrentIndex(0)
                self.note.setText("请为布局输入新的名称，内置预设不可覆盖。")
                return
            if name in profiles and QMessageBox.question(self,"保存布局","覆盖已有同名布局？")!=QMessageBox.StandardButton.Yes:
                return
            profiles[name] = values
        settings = host.options
        settings.setValue("rails/profiles",json.dumps(profiles))
        settings.setValue("rails/widths",values[0])
        settings.setValue("rails/compact",values[2])
        settings.setValue("rails/bottom",values[3])
        for i,on in enumerate(values[1]):
            settings.setValue(f"visible{i}",on)
        settings.setValue("keyboard/map",json.dumps(keys))
        settings.sync()
        if settings.status()!=QSettings.Status.NoError:
            self.note.setText("无法写入本地设置")
            return
        host.profiles = profiles
        apply_layout(host,values)
        assign(host,keys)
        super().accept()
