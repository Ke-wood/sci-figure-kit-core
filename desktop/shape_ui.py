"""Reusable native graph recipes, kept separate from the publication style library."""
from PySide6.QtWidgets import (QDialog,QFormLayout,QComboBox,QLabel,QLineEdit,QPushButton,
                               QHBoxLayout,QMessageBox)
from native_ui import publish
from shape_library import Shapes,capture,apply_recipe
from native_layers import LABELS,visible


class Templates(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel = panel
        self.uid = panel.doc.current
        self.setWindowTitle("个人图型 · 跨组复用")
        self.setMinimumWidth(420)
        self.library = Shapes(panel.doc.styles.library.directory)
        self.names = list(panel.layers.names)
        form = QFormLayout(self)
        self.source,self.target = QComboBox(),QComboBox()
        for combo in (self.source,self.target):
            combo.addItem("全部数据组 · 按顺序",None)
            for name in self.names:
                combo.addItem(name,name)
        form.addRow("收藏范围",self.source)
        self.title = QLineEdit()
        self.title.setMaxLength(80)
        self.title.setPlaceholderText("输入新图型名称")
        form.addRow("名称",self.title)
        row = QHBoxLayout()
        for op,label in [("save","收藏当前组合"),("rename","改名"),("remove","移除收藏")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _,action=op:self.run(action))
            row.addWidget(b)
        form.addRow(row)
        self.list = QComboBox()
        self.list.currentIndexChanged.connect(self.describe)
        form.addRow("个人图型",self.list)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        form.addRow(self.summary)
        form.addRow("应用到",self.target)
        self.note = QLabel("替换所选组的图层、符号和组内编组。保留目标数据、误差定义与显著性结果。")
        self.note.setWordWrap(True)
        form.addRow(self.note)
        row = QHBoxLayout()
        for op,label in [("reuse","直接复用当前组"),("apply","套用收藏")]:
            button = QPushButton(label)
            button.clicked.connect(lambda _,action=op:self.run(action))
            row.addWidget(button)
        form.addRow(row)
        self.run("load")

    def describe(self):
        recipe = self.list.currentData()
        if recipe is None:
            self.summary.setText("可先收藏当前组合，也可直接把一个组套用到其他组。")
            return
        flags = recipe["layers"]
        count = len(recipe["native"].get("extra",[]))
        roles = [label for role,label in LABELS.items() if role!="sig" and any(visible(f,role) for f in flags.values())]
        self.summary.setText(f"{len(flags)} 组 · {count} 个副本 · "+"、".join(roles))

    def run(self,op):
        panel = self.panel
        if panel.doc.current!=self.uid or self.names!=panel.layers.names:
            self.reject()
            return
        title = self.title.text().strip()
        old = self.list.currentText()
        try:
            if op in ("save","reuse"):
                obj = dict(panel.layers.obj,appearance=dict(panel.layers.obj["appearance"],fine=panel.fine.data))
                source = self.source.currentData()
                if op=="reuse" and source is None:
                    raise ValueError("请先在收藏范围选择一个来源组")
                recipe = capture(obj,[source] if source else self.names)
                if op=="save":
                    self.library.save(title,recipe)
            if op in ("apply","reuse"):
                if op=="apply":
                    recipe = self.list.currentData()
                    if recipe is None:
                        raise ValueError("请先选择个人图型")
                dest = self.target.currentData()
                targets = [dest] if dest else self.names
                if op=="reuse":
                    targets = [n for n in targets if n!=source]
                    if not targets:
                        raise ValueError("请选择不同的目标组")
                updated = apply_recipe(panel.fine.data,targets,recipe)
                publish(panel,updated)
                self.accept()
                return
            if op=="rename":
                self.library.rename(old,title)
            if op=="remove":
                if QMessageBox.question(self,"移除个人图型",f"移除「{old}」？已应用图形保持原样。")!=QMessageBox.StandardButton.Yes:
                    return
                self.library.remove(old)
            items = self.library.list_all()
            self.list.clear()
            for label,item in items.items():
                self.list.addItem(label,item)
            self.list.setCurrentIndex(max(0,self.list.findText(title)))
            self.describe()
            self.title.clear()
            if op!="load":
                self.note.setText("个人图型库已更新。")
        except (ValueError,OSError) as exc:
            self.note.setText(str(exc))
