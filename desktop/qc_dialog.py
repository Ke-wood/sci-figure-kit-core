from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QFormLayout,QSpinBox,QComboBox,QTableWidget,QTableWidgetItem,QDialogButtonBox,QLabel


class QCDialog(QDialog):
    def __init__(self,doc,source,previous=None):
        super().__init__(doc.tabs)
        self.setWindowTitle("Differential heatmap · Sample QC")
        self.resize(510,460)
        self.source = source
        info = previous["qc"] if previous else {}
        form = QFormLayout(self)
        self.top = QSpinBox()
        self.top.setRange(2,150)
        self.top.setValue(info.get("top",30))
        form.addRow("Heatmap · Top N",self.top)
        self.direction = QComboBox()
        self.direction.addItems(["Both","Up","Down"])
        self.direction.setCurrentText(info.get("direction","Both"))
        form.addRow("Direction",self.direction)
        note = QLabel("热图按 q < 0.05 且 |log₂FC| ≥ 1 筛选，逐行标准化。样本相关性、表达分布与 PCA 不按显著性筛选。批次可留空，最多 8 种，仅作注释。")
        note.setWordWrap(True)
        form.addRow(note)
        samples = doc.pages[source].tables["Samples"][1:]
        defaults = {}
        metadata = doc.pages[source].tables.get("SampleInfo")
        if metadata and "Batch" in metadata[0]:
            column = metadata[0].index("Batch")
            defaults = {r[0]:r[column] for r in metadata[1:]}
            if len(set(defaults.values()))>8:
                defaults = {}
        self.grid = QTableWidget(len(samples),3)
        self.grid.setHorizontalHeaderLabels(["Sample","Group","Batch · 可选"])
        self.grid.horizontalHeader().setStretchLastSection(True)
        for i,(name,group,_) in enumerate(samples):
            for j,value in enumerate([name,group,info.get("batch",defaults).get(name,"")]):
                item = QTableWidgetItem(value)
                if j<2:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.grid.setItem(i,j,item)
        form.addRow(self.grid)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def plan(self):
        batch = {self.grid.item(i,0).text():self.grid.item(i,2).text().strip()
                 for i in range(self.grid.rowCount()) if self.grid.item(i,2).text().strip()}
        return dict(method="expr_qc",annotation="none",unit="sample",interval="Descriptive",
                    qc=dict(upstream=self.source,top=self.top.value(),direction=self.direction.currentText(),batch=batch))
