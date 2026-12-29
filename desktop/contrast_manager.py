"""Run independent fits sequentially and compare their validated snapshots."""
from itertools import combinations

from PySide6.QtCore import Qt,QEventLoop
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDialog,QFormLayout,QHBoxLayout,QLabel,
    QLineEdit,QMessageBox,QProgressDialog,QPushButton,QSpinBox,QTableWidget,QTableWidgetItem,QVBoxLayout)

from analyze import Analyze
from methods import EXPRESSION,prepare_input
from sample_design import formula,validate_spec


def action(layout,title,callback):
    b = QPushButton(title)
    b.clicked.connect(lambda:callback())
    layout.addWidget(b)


def unique(used,name):
    base = name.strip()[:74].strip()
    if not base:
        raise ValueError("请填写对比名")
    name = base
    i = 1
    while name.casefold() in used:
        i += 1
        name = f"{base} {i}"
    used.add(name.casefold())
    return name


class Batch(QDialog):
    def __init__(self,doc,plan):
        super().__init__(doc.tabs)
        self.setWindowTitle("Batch contrasts · 2/2")
        self.resize(760,450)
        self.plan = plan
        self.groups = list(plan["design"]["weights"])
        box = QVBoxLayout(self)
        box.addWidget(QLabel("每行一个 Contrast，填写各组权重，权重和须为 0。生成预设会替换草稿。"))
        bar = QHBoxLayout()
        box.addLayout(bar)
        self.ref = QComboBox()
        self.ref.addItems(self.groups)
        bar.addWidget(self.ref)
        action(bar,"相对参照组",lambda:self.generate(True))
        action(bar,"全部两两比较",lambda:self.generate(False))
        action(bar,"＋ 自定义",lambda:self.add("Custom",plan["design"]["weights"]))
        self.grid = QTableWidget(0,len(self.groups)+1)
        self.grid.setHorizontalHeaderLabels(["Name",*self.groups])
        self.grid.setColumnWidth(0,220)
        action(bar,"移除当前行",lambda:self.grid.removeRow(self.grid.currentRow()))
        box.addWidget(self.grid)
        self.generate(False)
        action(box,"创建并依次运行",self.accept)

    def add(self,name,weights):
        i = self.grid.rowCount()
        self.grid.insertRow(i)
        for j,value in enumerate([name,*[weights.get(k,0) for k in self.groups]]):
            self.grid.setItem(i,j,QTableWidgetItem(str(value)))

    def generate(self,reference):
        self.grid.setRowCount(0)
        pairs = ((self.ref.currentText(),k) for k in self.groups) if reference else combinations(self.groups,2)
        for a,b in pairs:
            if a!=b:
                self.add(f"{b} vs {a}",{a:-1,b:1})

    def accept(self):
        try:
            self.jobs = []
            seen = set()
            if not 1<=self.grid.rowCount()<=28:
                raise ValueError("每批可运行 1–28 个对比")
            for i in range(self.grid.rowCount()):
                name = self.grid.item(i,0).text().strip()
                weights = tuple(float(self.grid.item(i,j+1).text()) for j in range(len(self.groups)))
                if not name or weights in seen:
                    raise ValueError("名称为空或权重重复")
                seen.add(weights)
                design = dict(self.plan["design"],weights=dict(zip(self.groups,weights)))
                validate_spec(design)
                self.jobs.append((None,name,dict(self.plan,design=design)))
        except ValueError as exc:
            QMessageBox.warning(self,"检查草稿",str(exc))
            return
        super().accept()


def run_batch(doc,table,jobs):
    used = {o["name"].casefold() for o in doc.book.items.values()}
    queue = []
    for uid,name,plan in jobs:
        prepare_input(table,plan,items=doc.book.items)
        if uid and doc.pages[uid].job:
            raise ValueError("所选对比正在运行")
        queue.append((uid,name if uid else unique(used,name),plan))
    progress = QProgressDialog("","完成当前项后停止",0,len(queue),doc.tabs)
    progress.setWindowModality(Qt.WindowModality.ApplicationModal)
    progress.setMinimumDuration(0)
    try:
        for i,(uid,name,plan) in enumerate(queue):
            progress.setLabelText(f"{i+1} / {len(queue)}    {name}")
            progress.setValue(i)
            if progress.wasCanceled():
                break
            src = table["id"]
            request = prepare_input(table,plan,items=doc.book.items)
            target = doc.book.analysis(src,name,plan,uid)
            if not uid:
                doc.make_page(target)
            doc.update_branch(target)
            report = doc.pages[target]
            doc.tabs.setCurrentWidget(report)
            doc.structure.emit()
            report.start(request,src)
            loop = QEventLoop()
            report.refreshed.connect(loop.quit)
            while report.job:
                loop.exec()
            report.refreshed.disconnect(loop.quit)
            if not report.snapshot:
                raise ValueError(name+" · "+report.message.text())
            if progress.wasCanceled():
                break
    finally:
        progress.close()
        progress.deleteLater()


class Manager(QDialog):
    def __init__(self,doc,table,previous):
        super().__init__(doc.tabs)
        self.setWindowTitle("Contrast manager · "+table["name"])
        self.resize(820,500)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("勾选同一模型的 2–8 项。共同有效检验范围内，各自 BH q < 0.05 且 |log2FC| ≥ 1。"))
        self.keys = [k for k in doc.book.children(table["id"])
                     if doc.book.items[k].get("plan",{}).get("method") in EXPRESSION]
        self.grid = QTableWidget(len(self.keys),5)
        self.grid.setHorizontalHeaderLabels(["比较 · 项目名称","Model","状态","Contrast","交集必含"])
        box.addWidget(self.grid)
        sources = previous.get("sources",[])
        self.keys.sort(key=lambda k:sources.index(k) if k in sources else len(sources))
        for i,k in enumerate(self.keys):
            obj = doc.book.items[k]
            spec = obj["plan"]
            design = spec.get("design")
            state = "就绪" if doc.pages[k].snapshot else "待运行"
            for j,value in enumerate([obj["name"],spec["method"],state,formula(design["weights"]) if design else "双组 · 无 SampleInfo",""]):
                item = QTableWidgetItem(value)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable)
                if not j and design:
                    item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked if k in sources else Qt.CheckState.Unchecked)
                if j==4 and design:
                    item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                    included = k not in sources or previous["mask"][sources.index(k)]=="1"
                    item.setCheckState(Qt.CheckState.Checked if included else Qt.CheckState.Unchecked)
                self.grid.setItem(i,j,item)
        self.grid.resizeColumnsToContents()
        self.grid.setColumnWidth(0,min(250,self.grid.columnWidth(0)))
        self.grid.setColumnWidth(3,min(270,self.grid.columnWidth(3)))
        bar = QHBoxLayout()
        box.addLayout(bar)
        action(bar,"＋ 批量创建",lambda:self.done(2))
        action(bar,"打开当前行",lambda:self.done(3))
        action(bar,"运行勾选的待运行项",lambda:self.done(4))
        form = QFormLayout()
        box.addLayout(form)
        self.direction = QComboBox()
        self.direction.addItems(["Both","Up","Down"])
        self.direction.setCurrentText(previous.get("direction","Both"))
        form.addRow("Direction",self.direction)
        self.top = QSpinBox()
        self.top.setRange(1,100)
        self.top.setValue(previous.get("top",12))
        form.addRow("Heatmap · Top N",self.top)
        self.focus = QLineEdit(previous.get("focus",""))
        self.focus.setPlaceholderText("留空按命中数和 q 自动选择")
        form.addRow("Forest · Feature ID",self.focus)
        self.exact = QCheckBox("仅限必含项命中，排除其他已选对比的命中")
        self.exact.setChecked(previous.get("exact",False))
        form.addRow("Intersection",self.exact)
        box.addWidget(QLabel("第一列选择比较范围，最后一列在该范围内指定交集。Both 允许命中方向相反。"))
        action(box,"联合比较 · 复用已有结果",self.accept)

    def selected(self):
        return [k for i,k in enumerate(self.keys) if self.grid.item(i,0).checkState()==Qt.CheckState.Checked]

    def plan(self):
        keys = self.selected()
        mask = "".join("1" if self.grid.item(self.keys.index(k),4).checkState()==Qt.CheckState.Checked else "0" for k in keys)
        cfg = dict(sources=keys,direction=self.direction.currentText(),top=self.top.value(),
                   focus=self.focus.text().strip(),mask=mask,exact=self.exact.isChecked())
        return dict(method="joint",joint=cfg,unit="feature",annotation="none",interval="Model intervals")


def extract(doc):
    """Materialize the selected IDs in source order, leaving normalization untouched."""
    from uuid import uuid4
    from copy import deepcopy
    report = doc.results
    if not report or not report.snapshot:
        return
    selected = {row[0] for row in report.tables.get("Intersection",[])[1:]}
    if not selected:
        return
    items = doc.book.items
    joint = items[doc.analysis]
    source = items[joint["source"]]
    rows = [list(r) for r in source["rows"] if r[0].strip() in selected]
    try:
        if len(rows)!=len(selected):
            raise ValueError("来源与交集不匹配，请重新运行")
        name = unique({v["name"].casefold() for v in items.values()},"Intersection · "+joint["name"])
        uid = doc.book.put(dict(deepcopy(source),id=str(uuid4()),name=name,rows=rows))
        doc.make_page(uid)
        doc.update_branch(uid)
        doc.tabs.setCurrentWidget(doc.pages[uid])
        doc.structure.emit()
    except ValueError as exc:
        QMessageBox.warning(doc.tabs,"提取交集",str(exc))


def manage(doc,uid=None):
    items = doc.book.items
    table = items[items[uid]["source"] if uid else doc.book.lineage(doc.current)[0]]
    dialog = Manager(doc,table,items[uid]["plan"]["joint"] if uid else {})
    dialogs = [dialog]
    try:
        while (choice:=dialog.exec()):
            if choice==2:
                setup = Analyze(doc)
                dialogs.append(setup)
                setup.batch_mode = True
                setup.setWindowTitle("Batch contrasts · 1/2 · 配置 SampleInfo 与模型")
                setup.source.setEnabled(False)
                for i in reversed(range(setup.method.count())):
                    if setup.method.itemData(i) not in EXPRESSION:
                        setup.method.removeItem(i)
                setup.layout().setRowVisible(setup.name,False)
                setup.make_graph.hide()
                setup.run.setText("下一步 · 编辑多个 Contrast")
                if not setup.exec():
                    continue
                batch = Batch(doc,setup.batch_plan)
                dialogs.append(batch)
                if not batch.exec():
                    continue
                return run_batch(doc,table,batch.jobs)
            if choice==3:
                if dialog.grid.currentRow()<0:
                    continue
                return doc.tabs.setCurrentWidget(doc.pages[dialog.keys[dialog.grid.currentRow()]])
            if choice==4:
                jobs = [(k,items[k]["name"],items[k]["plan"]) for k in dialog.selected() if not doc.pages[k].snapshot]
                if not jobs:
                    continue
                return run_batch(doc,table,jobs)
            plan = dialog.plan()
            try:
                request = prepare_input(table,plan,doc.pages,items)
                if uid and len(plan["joint"]["sources"])>3 and any(
                        items[g].get("appearance",{}).get("view")=="venn" for g in doc.book.children(uid)):
                    raise ValueError("已有关联 Venn 图，扩展到 4 组以上请先改为 UpSet 或新建比较")
            except ValueError as exc:
                QMessageBox.warning(doc.tabs,"检查所选对比",str(exc))
                continue
            name = items[uid]["name"] if uid else unique({v["name"].casefold() for v in items.values()},"Joint contrasts")
            target = doc.book.analysis(table["id"],name,plan,uid)
            if not uid:
                doc.make_page(target)
            selected = doc.linked_graph(target) if not uid else target
            doc.update_branch(target)
            doc.tabs.setCurrentWidget(doc.pages[selected])
            doc.structure.emit()
            doc.pages[target].start(request,table["id"])
            return
    except ValueError as exc:
        QMessageBox.warning(doc.tabs,"Contrast",str(exc))
    finally:
        for window in dialogs:
            window.deleteLater()
