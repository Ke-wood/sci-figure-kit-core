"""Review and atomically apply an explicit rectangle of literal cell changes."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QCheckBox,
    QTableWidget,QTableWidgetItem,QLineEdit,QPushButton)
from clean_values import clean
from inline_groups import block


class Cleanup(QDialog):
    def __init__(self,grid):
        super().__init__(grid)
        self.grid = grid
        self.view = view = grid.surface()
        ranges = view.selectedRanges()
        if len(ranges)!=1:
            raise ValueError("请先选择一个连续的数据区域")
        self.original = grid.state
        if view is grid:
            self.cols,self.rows = self.original
        else:
            self.cols = [f"{name} · R{k+1}" for name in view.groups for k in range(view.n)]
            self.rows = block(view)
        r = ranges[0]
        self.bounds = (r.topRow(),r.leftColumn(),r.bottomRow(),r.rightColumn())
        self.setWindowTitle("清洗选区")
        self.resize(720,460)
        body = QVBoxLayout(self)
        body.addWidget(QLabel(f"已选 {r.rowCount()} 行 × {r.columnCount()} 列。请核对 ID、组名与数值，应用后可整步撤销。"))
        tools = QHBoxLayout()
        body.addLayout(tools)
        self.trim = QCheckBox("去首尾空白")
        self.trim.setChecked(True)
        self.widths = QCheckBox("全角数字与符号转半角")
        self.decimal = QCheckBox("小数逗号转点（跳过疑似千分位）")
        for box in (self.trim,self.widths,self.decimal):
            tools.addWidget(box)
            box.toggled.connect(self.preview)
        self.markers = QLineEdit()
        self.markers.setPlaceholderText("可选 · 将指定标记置空，分号分隔，区分大小写，例如 NA;N/A")
        self.markers.textChanged.connect(self.preview)
        body.addWidget(self.markers)
        t = self.changes = QTableWidget(0,4)
        t.setHorizontalHeaderLabels(["行","列","原值","清洗后"])
        t.setEditTriggers(t.EditTrigger.NoEditTriggers)
        t.horizontalHeader().setStretchLastSection(True)
        t.setColumnWidth(1,180)
        t.setColumnWidth(2,180)
        body.addWidget(t)
        self.note = QLabel()
        body.addWidget(self.note)
        buttons = QHBoxLayout()
        body.addLayout(buttons)
        buttons.addStretch()
        self.apply_button = QPushButton("应用选区修改")
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.apply_button.clicked.connect(lambda:grid.safe(self.apply))
        for b in (cancel,self.apply_button):
            b.setAutoDefault(False)
            buttons.addWidget(b)
        self.preview()

    def preview(self):
        missing = [s.strip() for s in self.markers.text().split(";") if s.strip()]
        self.result,changes = clean(self.cols,self.rows,self.bounds,self.trim.isChecked(),
                                    self.widths.isChecked(),self.decimal.isChecked(),missing)
        self.changes.setRowCount(min(200,len(changes)))
        for row,(i,j,old,new) in enumerate(changes[:200]):
            for col,text in enumerate((str(i+1),self.cols[j],repr(old),repr(new) if new else "〈空白〉")):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                self.changes.setItem(row,col,cell)
        blanks = sum(not new for _,_,_,new in changes)
        self.note.setText(f"共修改 {len(changes)} 格，置空 {blanks} 格，预览前 200 项。关联 {len(self.grid.downstream())} 个对象。")
        self.apply_button.setEnabled(bool(changes))

    def apply(self):
        if self.grid.state is not self.original or self.grid.surface() is not self.view:
            raise ValueError("原表已变化，请重新预览")
        if self.view is self.grid:
            self.grid.commit(self.cols,self.result)
        else:
            a,b,c,d = self.bounds
            self.view.write(a,b,[r[b:d+1] for r in self.result[a:c+1]])
        self.accept()
