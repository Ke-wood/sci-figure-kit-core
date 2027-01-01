"""Named native-layer selections owned by one graph."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLineEdit,QLabel,
                               QPushButton,QComboBox)
from native_bundles import manage,membership
from native_ui import publish


class Manager(QDialog):
    def __init__(self,page):
        super().__init__(page)
        self.page = page
        self.setWindowTitle("图层编组")
        self.setMinimumWidth(400)
        root = QVBoxLayout(self)
        self.note = QLabel()
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.pick = QComboBox()
        root.addWidget(self.pick)
        self.name = QLineEdit()
        self.name.setPlaceholderText("输入新名称")
        self.name.setMaxLength(80)
        root.addWidget(self.name)
        row = QHBoxLayout()
        root.addLayout(row)
        for key,label in (("create","新建编组"),("select","选中成员"),("rename","改名"),("lock","锁定 / 解锁"),("remove","解组")):
            button = QPushButton(label)
            button.clicked.connect(lambda _,op=key:self.action(op))
            row.addWidget(button)
        root.addWidget(QLabel("锁定保护位置、尺寸及层级。解组保留图层。每次修改可单独撤销。"))
        selected = {key for kind,key in page.fixed_selection if kind=="native"}
        self.items = [k for k in page.marks if k in selected]
        index = membership(page.panel.fine.data)
        self.refresh(next((index[k]["name"] for k in self.items if k in index),None))

    def refresh(self,current):
        self.pick.clear()
        for b in self.page.panel.fine.data.get("native",{}).get("bundles",[]):
            self.pick.addItem(("锁定 · " if b["locked"] else "")+b["name"]+f'  ({len(b["members"])} 层)',b["name"])
        self.pick.setCurrentIndex(max(0,self.pick.findData(current)))
        self.note.setText(f"已选 {len(self.items)} 层。输入名称新建编组，或从列表管理已有编组。"
                          if len(self.items)>=2 else "新建前请开启「图层直调」，选择至少两个可见数据层。")

    def action(self,op):
        page = self.page
        if not page.active():
            return self.reject()
        fine = page.panel.fine.data
        name = self.name.text().strip()
        old = self.pick.currentData()
        if op=="select":
            members = [k for k,g in membership(fine).items() if g["name"]==old and k in page.marks]
            if not members:
                self.note.setText("请开启图层直调并确认成员可见。")
                return
            from mark_group import select
            select(page,members)
            return self.accept()
        try:
            result = manage(fine,op,name if op=="create" else old,self.items,name)
            publish(page.panel,result)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.name.clear()
        self.refresh(name if op in ("create","rename") else old)
        self.note.setText("已保存到当前图形，可用 Ctrl+Z 撤销。")
