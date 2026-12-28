"""Named group weights, no formula evaluation or project-provided R code."""
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import (QCheckBox,QListWidget,QListWidgetItem,QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,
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
        control = QHBoxLayout()
        self.paired = QCheckBox("Paired · Subject")
        self.batch = QCheckBox("Batch")
        for button in (self.paired,self.batch):
            control.addWidget(button)
            button.toggled.connect(self.preview)
        form.addRow("固定效应",control)
        self.covariates = QListWidget()
        self.covariates.setMaximumHeight(82)
        self.covariates.itemChanged.connect(self.preview)
        form.addRow("数值协变量",self.covariates)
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
            selected = old.get("adjust",[])
            self.paired.setChecked("Subject" in selected)
            self.batch.setChecked("Batch" in selected)
            for i in range(self.covariates.count()):
                item = self.covariates.item(i)
                if item.text() in selected:
                    item.setCheckState(Qt.CheckState.Checked)
            self.preview()

    def refresh(self):
        self.case.clear()
        self.ref.clear()
        self.groups = []
        self.records = []
        self.grid.setRowCount(0)
        self.covariates.clear()
        for button in (self.batch,self.paired):
            button.setChecked(False)
            button.setEnabled(False)
        self.form.setRowVisible(self.covariates,False)
        key = self.sheet.currentData()
        if not key:
            self.note.setText("独立样本表请从 New table 创建 SampleInfo，前两列为 Sample 和 Group。")
            return
        try:
            self.records = align(self.cols,self.items[key])
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        fields = headers(self.items[key])[2:]
        self.paired.setEnabled("Subject" in fields)
        self.batch.setEnabled("Batch" in fields)
        for field in fields:
            if field not in ("Subject","Batch"):
                item = QListWidgetItem(field)
                item.setCheckState(Qt.CheckState.Unchecked)
                self.covariates.addItem(item)
        self.form.setRowVisible(self.covariates,self.covariates.count()>0)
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
        fields = [name for name,box in (("Subject",self.paired),("Batch",self.batch)) if box.isChecked()]
        fields.extend(self.covariates.item(i).text() for i in range(self.covariates.count())
                      if self.covariates.item(i).checkState()==Qt.CheckState.Checked)
        if fields:
            spec["adjust"] = fields
        design_request(self.cols,spec,self.items[key])
        return spec

    def preview(self):
        try:
            spec = self.spec()
            if spec:
                fields = spec.get("adjust",[])
                parameters = len(self.groups)+sum(len({r[k] for r in self.records})-1
                    if k in ("Subject","Batch") else 1 for k in fields)
                note = formula(spec["weights"])+f" · 残差自由度 {len(self.records)-parameters}"
                subjects = [r["Subject"] for r in self.records if r.get("Subject")]
                if len(subjects)>len(set(subjects)) and "Subject" not in fields:
                    note += "\n检测到重复 Subject，当前按独立样本拟合，请核实配对设计。"
                note += "\n以权重列为准。每个 Contrast 单独做 BH 校正，控制项采用加性固定效应。"
                self.note.setText(note)
        except ValueError as exc:
            self.note.setText(str(exc))

    def accept(self):
        try:
            self.result_spec = self.spec()
        except ValueError as exc:
            QMessageBox.warning(self,"请核对设计",str(exc))
            return
        super().accept()
