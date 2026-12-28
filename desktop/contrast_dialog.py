"""Named group weights, no formula evaluation or project-provided R code."""
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,
                               QLabel,QTableWidget,QTableWidgetItem,QPushButton,QMessageBox)
from sample_design import align,design_request,formula
from sheet_formats import headers


class ContrastDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle("SampleInfo · Contrast")
        self.resize(550,430)
        self.items = parent.book.items
        self.cols = headers(self.items[parent.source.currentData()])
        self.form = form = QFormLayout(self)
        self.sheet = QComboBox()
        self.sheet.addItem("使用原两组列名 · Group:Sample",None)
        for uid,item in self.items.items():
            if item.get("layout")=="SampleInfo":
                self.sheet.addItem(item["name"],uid)
        form.addRow("样本信息表",self.sheet)
        row = QHBoxLayout()
        self.case,self.ref = QComboBox(),QComboBox()
        row.addWidget(self.case)
        row.addWidget(QLabel("−"))
        row.addWidget(self.ref)
        pair = QPushButton("填入权重")
        pair.clicked.connect(self.pair)
        row.addWidget(pair)
        form.addRow("两组快捷选择",row)
        self.grid = QTableWidget(0,3)
        self.grid.setHorizontalHeaderLabels(["Group","n","Contrast weight"])
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.grid.setMaximumHeight(200)
        form.addRow(self.grid)
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        old = parent.design or {}
        if old:
            self.sheet.setCurrentIndex(max(0,self.sheet.findData(old["sheet"])))
        elif parent.preferred_sheet:
            self.sheet.setCurrentIndex(self.sheet.findData(parent.preferred_sheet))
        elif self.sheet.count()>1:
            self.sheet.setCurrentIndex(1)
        self.sheet.currentIndexChanged.connect(self.refresh)
        self.grid.itemChanged.connect(self.preview)
        self.refresh()
        if old and set(old["weights"])==set(self.groups):
            self.fill(old["weights"])

    def refresh(self):
        self.case.clear()
        self.ref.clear()
        self.groups = []
        self.grid.setRowCount(0)
        key = self.sheet.currentData()
        if not key:
            self.note.setText("独立样本表请从 New table 创建 SampleInfo，前两列为 Sample 和 Group。")
            return
        try:
            self.records = align(self.cols,self.items[key])
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        names = [r["Group"] for r in self.records]
        self.groups = list(dict.fromkeys(names))
        self.case.addItems(self.groups)
        self.ref.addItems(self.groups)
        self.case.setCurrentIndex(1)
        with QSignalBlocker(self.grid):
            self.grid.setRowCount(len(self.groups))
            for i,name in enumerate(self.groups):
                for j,value in enumerate([name,str(names.count(name)),"0"]):
                    item = QTableWidgetItem(value)
                    if j<2:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.grid.setItem(i,j,item)
        self.pair()

    def pair(self):
        if self.groups:
            self.fill({g:int(g==self.case.currentText())-int(g==self.ref.currentText()) for g in self.groups})

    def fill(self,weights):
        with QSignalBlocker(self.grid):
            for i,g in enumerate(self.groups):
                self.grid.item(i,2).setText(str(weights[g]))
        self.preview()

    def spec(self):
        key = self.sheet.currentData()
        if not key:
            return None
        try:
            weights = {g:float(self.grid.item(i,2).text()) for i,g in enumerate(self.groups)}
        except ValueError:
            raise ValueError("请输入数值权重") from None
        spec = dict(sheet=key,weights=weights)
        design_request(self.cols,spec,self.items[key])
        return spec

    def preview(self):
        try:
            spec = self.spec()
            if spec:
                self.note.setText(formula(spec["weights"])+"\n以权重列为准。各组共同拟合，每个 Contrast 独立进行 BH 校正。")
        except ValueError as exc:
            self.note.setText(str(exc))

    def accept(self):
        try:
            self.result_spec = self.spec()
        except ValueError as exc:
            QMessageBox.warning(self,"请核对设计",str(exc))
            return
        super().accept()
