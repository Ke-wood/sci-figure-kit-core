"""Share presentation settings without moving observations or annotations."""
from copy import deepcopy
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QPushButton,QMenu,
                               QInputDialog,QMessageBox)
from graph_style import resolve,validate_style
from style_library import ALLOWED_FINE_KEYS,StyleLibrary


class SharedStyles(QObject):
    copied = Signal()

    def __init__(self,directory):
        super().__init__()
        self.library = StyleLibrary(directory)
        self.clip = None


def portable(style):
    out = dict(style,title="",view="original")
    fine = out.pop("fine",{})
    selected = {k:v for k,v in fine.items() if k in ALLOWED_FINE_KEYS}
    if selected:
        out["fine"] = selected
    validate_style(out)
    return deepcopy(out)


def transfer(style,target,names):
    out = deepcopy(target)
    incoming = portable(style)
    for key in ("theme","font","marker","stroke","grid"):
        out[key] = incoming[key]
    fine = out.pop("fine",{})
    source = incoming.get("fine",{})
    for key in ALLOWED_FINE_KEYS:
        if key in ("colors","symbols"):
            local = fine.pop(key,{})
            remote = source.get(key,{})
            if not remote:
                continue
            matches = {k:v for k,v in remote.items() if not k or k in names}
            if "" not in matches:
                matches = {**{k:v for k,v in local.items() if k and k in names},**matches}
            if matches:
                fine[key] = matches
        elif key in source:
            fine[key] = source[key]
        else:
            fine.pop(key,None)
    if fine:
        out["fine"] = fine
    validate_style(out)
    return out


class StyleBar(QWidget):
    def __init__(self,panel):
        super().__init__()
        self.panel = panel
        self.shared = panel.doc.styles
        self.setStyleSheet("QPushButton {padding: 4px 3px;}")
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        self.copy_button = QPushButton("复制样式")
        self.paste_button = QPushButton("粘贴样式")
        presets = QPushButton("个人模板")
        for button in (self.copy_button,self.paste_button,presets):
            row.addWidget(button)
        if self.shared is None:
            self.hide()
            return
        tip = "工作台内跨项目复用样式，按组名匹配。保留目标图型、标题、坐标范围与统计标注。"
        self.copy_button.setToolTip(tip)
        self.paste_button.setToolTip(tip)
        self.copy_button.clicked.connect(self.copy)
        self.paste_button.clicked.connect(lambda:self.apply(self.shared.clip))
        self.paste_button.setEnabled(self.shared.clip is not None)
        self.shared.copied.connect(self.available)
        self.menu = QMenu(self)
        self.menu.aboutToShow.connect(self.populate)
        presets.setMenu(self.menu)

    def available(self):
        self.paste_button.setEnabled(True)

    def current(self):
        doc = self.panel.doc
        obj = doc.book.items[doc.current]
        return resolve(obj,doc.book.items[obj["source"]].get("plan",{}))

    def copy(self):
        self.shared.clip = portable(self.current())
        self.shared.copied.emit()
        self.panel.note.setText("样式已复制 · 可切换项目或图形后粘贴")

    def apply(self,style):
        doc = self.panel.doc
        groups = self.panel.fine.group
        names = {groups.itemText(i) for i in range(groups.count())}
        appearance = transfer(style,self.current(),names)
        if appearance==self.current():
            self.panel.note.setText("当前图已使用相同样式")
            return
        self.panel.apply_change(dict(doc.book.items[doc.current],appearance=appearance),refresh=True)

    def shapes(self,window=False):
        dock = getattr(self.panel.window(),"shape_dock",None)
        if dock and not window:
            dock.show()
            dock.raise_()
            dock.sync()
            return
        if dock:
            dock.hide()
        if self.panel.layers.names:
            from shape_ui import Templates
            previous = getattr(self,"shape_dialog",None)
            if previous is not None:
                previous.close()
            self.shape_dialog = Templates(self.panel)
            self.shape_dialog.finished.connect(self.release_shapes)
            self.shape_dialog.show()

    def release_shapes(self):
        self.sender().deleteLater()
        self.shape_dialog = None

    def populate(self):
        menu = self.menu
        menu.clear()
        if self.panel.layers.names:
            menu.addAction("停靠个人图型库",lambda:self.shapes())
            menu.addAction("个人图型与跨组复用 · 独立窗口…",lambda:self.shapes(True))
        menu.addAction("收藏当前样式…",lambda:self.manage("save"))
        menu.addSeparator()
        try:
            items = self.shared.library.list_all()
        except (ValueError,OSError) as exc:
            menu.addAction(str(exc)).setEnabled(False)
            return
        if not items:
            menu.addAction("尚未收藏样式").setEnabled(False)
            return
        for name,style in items.items():
            menu.addAction(name.replace("&","&&"),lambda checked=False,s=style:self.apply(s))
        menu.addSeparator()
        for title,action in (("重命名模板","rename"),("移除收藏","remove")):
            sub = menu.addMenu(title)
            for name in items:
                sub.addAction(name.replace("&","&&"),lambda checked=False,n=name,a=action:self.manage(a,n))

    def manage(self,action,name=""):
        library = self.shared.library
        try:
            if action=="remove":
                if QMessageBox.question(self,"移除收藏",f"移除「{name}」？已应用的图形保持不变。")!=QMessageBox.StandardButton.Yes:
                    return
                library.remove(name)
                self.panel.note.setText("已移除模板 · "+name)
                return
            value,ok = QInputDialog.getText(self,"个人模板","模板名称",text=name)
            if not ok:
                return
            value = value.strip()
            if action=="save":
                library.save(value,portable(self.current()))
            elif value!=name:
                library.rename(name,value)
            self.panel.note.setText("已保存到个人模板 · "+value)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,"个人模板",str(exc))
