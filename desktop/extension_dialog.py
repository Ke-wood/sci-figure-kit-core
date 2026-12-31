"""Compose registered Mod actions using the normal document and undo history."""
from uuid import uuid4

from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QComboBox,
                               QLineEdit,QListWidget,QCheckBox)
from extension_fields import ExtensionFields
from extensions import discover,compose,analyze_plan
from methods import METHODS,prepare_input
from linked import summarize
from sheet_formats import descriptive


class Extensions(QDialog):
    def __init__(self,host,mode=None,preferred=None):
        super().__init__(host)
        self.setWindowTitle("Mod 组合 · Analyze / Graph")
        self.resize(515,430)
        self.doc = doc = host.active
        self.obj = doc.book.items[doc.current]
        self.chain = doc.book.lineage(doc.current)
        self.table = doc.book.items[self.chain[0]]
        self.graph = self.obj["kind"]=="graph" and mode!="analysis"
        self.plan = doc.book.items[self.chain[1]].get("plan",{}) if self.graph else {}
        self.steps = []
        result = discover()
        self.entries = result["entries"]
        main = QVBoxLayout(self)
        main.addWidget(QLabel(("Graph · "+self.obj["name"]) if self.graph else ("Analyze · "+self.table["name"])))
        self.menu = QComboBox()
        main.addWidget(self.menu)
        self.tip = QLabel()
        self.tip.setWordWrap(True)
        main.addWidget(self.tip)
        self.fields = ExtensionFields()
        main.addWidget(self.fields)
        self.scope = QComboBox()
        self.scope.addItem("全部分组",None)
        self.unit = QLineEdit()
        self.unit.setPlaceholderText("实验单位，例如 animal")
        self.create = QCheckBox("新建关联图形")
        self.create.setChecked(not self.graph)
        if self.graph:
            if not self.plan:
                try:
                    for name,*_ in summarize(descriptive(self.table),"SD"):
                        self.scope.addItem(name,name)
                except ValueError:
                    pass
            main.addWidget(self.scope)
            self.queue = QListWidget()
            row = QHBoxLayout()
            for text,fn in [("加入组合 ↓",self.enqueue),("移除选中",self.remove)]:
                button = QPushButton(text)
                button.clicked.connect(fn)
                row.addWidget(button)
            main.addLayout(row)
            main.addWidget(self.queue)
        else:
            main.addWidget(self.unit)
        main.addWidget(self.create)
        self.status = QLabel()
        self.status.setWordWrap(True)
        main.addWidget(self.status)
        self.run = QPushButton("应用列表 · 空列表时应用当前项" if self.graph else "运行分析")
        self.run.clicked.connect(self.apply)
        main.addWidget(self.run)
        for key,e in self.entries.items():
            if self.graph:
                if e["kind"]!="graph" or self.plan.get("method","describe") not in e["methods"]:
                    continue
            elif (self.table["kind"]!="table" or e["kind"]!="analysis"
                  or self.table.get("layout","Long") not in METHODS[e["method"]][1]):
                continue
            self.menu.addItem(e["label"]+"  /  "+key,key)
        if preferred:
            self.menu.setCurrentIndex(self.menu.findData(preferred))
        self.run.setEnabled(self.menu.currentIndex()>=0)
        self.menu.currentIndexChanged.connect(self.changed)
        self.changed()
        if result["issues"]:
            self.status.setText(str(result["issues"]))

    def changed(self):
        if self.menu.currentIndex()<0:
            self.tip.setText("当前对象没有兼容的 Mod。请在数据表或图形页打开。")
            return
        e = self.entries[self.menu.currentData()]
        self.fields.set_fields(e.get("fields",{}))
        self.scope.setCurrentIndex(0)
        self.scope.setEnabled(bool(set(e.get("patch",{}))&{"add","remove","palette","widths","split"}))
        self.tip.setText(("按列表顺序应用，后项覆盖同名属性。整次修改可撤销。" if self.graph
                          else METHODS[e["method"]][2])+"  ·  v"+e["version"])

    def step(self):
        step = dict(id=self.menu.currentData(),params=self.fields.values())
        if self.graph and self.scope.currentData() is not None:
            step["groups"] = [self.scope.currentData()]
        return step

    def enqueue(self):
        if self.menu.currentIndex()>=0:
            self.steps.append(self.step())
            self.queue.addItem(self.menu.currentText()+" · "+self.scope.currentText()+" "+str(self.fields.values()))

    def remove(self):
        i = self.queue.currentRow()
        if i>=0:
            self.steps.pop(i)
            self.queue.takeItem(i)

    def apply(self):
        try:
            if self.graph:
                self.apply_graph()
            else:
                self.apply_analysis()
        except (ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError) as exc:
            self.status.setText(str(exc))
            return
        self.accept()

    def apply_graph(self):
        doc = self.doc
        item = compose(self.entries,self.steps or [self.step()],self.obj,self.plan,self.table)
        if not self.create.isChecked():
            doc.graph_panel.apply_change(item,refresh=True)
            return
        key = doc.linked_graph(self.chain[1],create=True)
        target = doc.book.items[key]
        doc.book.put(dict(item,id=key,name=target["name"]))
        doc.update_branch(key)
        doc.tabs.setCurrentWidget(doc.pages[key])
        doc.structure.emit()

    def apply_analysis(self):
        create_analysis(self.doc,self.table,self.entries,self.step(),self.unit.text().strip(),self.create.isChecked())


def create_analysis(doc,table,entries,step,unit,create_graph):
    plan,stamp = analyze_plan(entries,step,unit)
    base = entries[step["id"]]["label"][:58]
    used = {o["name"].casefold() for o in doc.book.items.values()}
    i = 1
    while f"{base} {i}".casefold() in used:
        i += 1
    item = dict(id=str(uuid4()),kind="analysis",name=f"{base} {i}",source=table["id"],
                error=plan["interval"],extensions=[stamp])
    if plan["method"]=="describe":
        summarize(descriptive(table),plan["interval"])
    else:
        item["plan"] = plan
        request = prepare_input(table,plan,items=doc.book.items)
    key = doc.book.put(item)
    doc.make_page(key)
    selected = doc.linked_graph(key) if create_graph else key
    doc.update_branch(key)
    doc.tabs.setCurrentWidget(doc.pages[selected])
    doc.structure.emit()
    if "plan" in item:
        doc.pages[key].start(request,table["id"])


def install_menu(host,bar,action,mode):
    """Leave the primary click intact, populate the arrow menu on demand."""
    from PySide6.QtWidgets import QMenu,QToolButton
    button = bar.widgetForAction(action)
    menu = QMenu(button)
    button.setMenu(menu)
    button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

    def launch(key):
        dialog = Extensions(host,mode,key)
        dialog.exec()
        dialog.deleteLater()

    def refresh():
        menu.clear()
        doc = host.active
        if not doc:
            return
        items = doc.book.items
        chain = doc.book.lineage(doc.current)
        if mode=="graph" and not doc.picker.isHidden():
            menu.addAction("结果与候选图并排预览…",host.gallery)
            menu.addSeparator()
        if mode=="graph" and items[doc.current]["kind"]!="graph":
            menu.addAction("打开一张图以组合 Mod").setEnabled(False)
            return
        table = items[chain[0]]
        for key,e in discover()["entries"].items():
            if e["kind"]!=mode or table["kind"]!="table":
                continue
            if mode=="analysis":
                if table.get("layout","Long") not in METHODS[e["method"]][1]:
                    continue
            elif items[chain[1]].get("plan",{}).get("method","describe") not in e["methods"]:
                continue
            item = menu.addAction(e["label"]+"  /  "+key.split("/")[0])
            item.triggered.connect(lambda checked=False,k=key:launch(k))
        if not menu.actions():
            menu.addAction("暂无兼容的 Mod 扩展").setEnabled(False)
    menu.aboutToShow.connect(refresh)
    return menu
