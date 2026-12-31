"""Stage column edits by original index. Never parse or rewrite stored values."""
import math
import statistics
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QLabel,QHBoxLayout,QVBoxLayout,
    QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox)
from sheet_formats import check_grid

PREFIX = {"Column":0,"Grouped":1,"Matrix":1,"GroupedMatrix":2}
ROLE = Qt.ItemDataRole.UserRole


def describe(kind,values):
    filled = [v for v in values if v.strip()]
    note = "—"
    if kind=="Column" and filled:
        try:
            nums = list(map(float,filled))
            if not all(math.isfinite(n) for n in nums):
                raise ValueError
            sd = f"{statistics.stdev(nums):.5g}" if len(nums)>1 else "—"
            note = f"{statistics.mean(nums):.5g} ± {sd}"
        except (ValueError,OverflowError):
            note = "检查数值"
    return str(len(filled)),str(len(values)-len(filled)),note


class Columns(QDialog):
    def __init__(self,grid):
        super().__init__(grid)
        self.grid = grid
        self.original = grid.state
        cols,rows = self.original
        self.fixed = PREFIX.get(grid.kind,len(cols))
        self.setWindowTitle("列管理   ·   "+grid.kind)
        self.resize(640,420)
        root = QVBoxLayout(self)
        info = "双击修改列名。"
        if grid.kind not in PREFIX:
            info += "此表的列顺序受分析格式约束。"
        elif self.fixed:
            info += f"前 {self.fixed} 列为标签或分组，固定位置。"
        else:
            info += "按列计算样本 SD，忽略空格。配对设计请另核对完整配对。"
        root.addWidget(QLabel(info))
        self.list = t = QTableWidget(0,5)
        t.setHorizontalHeaderLabels(["列名","原列","非空","空白","Mean ± SD"])
        t.setColumnHidden(4,grid.kind!="Column")
        t.setSelectionBehavior(t.SelectionBehavior.SelectRows)
        t.setSelectionMode(t.SelectionMode.SingleSelection)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        t.setAlternatingRowColors(True)
        root.addWidget(t)
        for j,name in enumerate(cols):
            self.insert(name,j,[r[j] for r in rows])
        if grid.kind=="Column":
            t.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.Fixed)
            width = max(t.fontMetrics().horizontalAdvance(t.item(i,4).text()) for i in range(t.rowCount()))
            t.setColumnWidth(4,max(width,t.fontMetrics().horizontalAdvance("Mean ± SD"))+36)
        bar = QHBoxLayout()
        root.addLayout(bar)
        self.tools = []
        for label,fn in (("上移",lambda:self.move_row(-1)),("下移",lambda:self.move_row(1)),
                         ("添加列",self.append),("移除列",self.remove)):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            bar.addWidget(b)
            self.tools.append(b)
        t.currentCellChanged.connect(self.refresh)
        t.setCurrentCell(max(0,grid.currentColumn()),0)
        self.refresh()
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("应用")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self.links = grid.downstream()
        self.status.setText("关联对象 "+str(len(self.links))+" 个。列名或顺序改变后请核对分析变量与组别。")
        self.status.setToolTip("\n".join(self.links))

    def insert(self,name,source,values):
        t = self.list
        i = t.rowCount()
        t.insertRow(i)
        for j,value in enumerate((name,str(source+1) if source is not None else "新增",
                                  *describe(self.grid.kind,values))):
            cell = QTableWidgetItem(value)
            if j:
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            else:
                cell.setData(ROLE,source)
            t.setItem(i,j,cell)

    def refresh(self,*_):
        i,n = self.list.currentRow(),self.list.rowCount()
        for b,on in zip(self.tools,(i>self.fixed,self.fixed<=i<n-1,
                                     self.grid.kind in PREFIX and n<64,
                                     i>=self.fixed and n>(4 if self.grid.kind=="GroupedMatrix" else 2))):
            b.setEnabled(on)

    def move_row(self,step):
        t = self.list
        i = t.currentRow()
        if min(i,i+step)<self.fixed or max(i,i+step)>=t.rowCount():
            return
        for j in range(t.columnCount()):
            a,b = t.takeItem(i,j),t.takeItem(i+step,j)
            t.setItem(i,j,b)
            t.setItem(i+step,j,a)
        t.setCurrentCell(i+step,0)

    def names(self):
        return [self.list.item(i,0).text().strip() for i in range(self.list.rowCount())]

    def append(self):
        cols = self.names()
        self.insert(self.grid.extend(cols,len(cols)+1)[-1],None,[""]*len(self.original[1]))
        self.list.setCurrentCell(len(cols),0)
        self.refresh()

    def remove(self):
        self.list.removeRow(self.list.currentRow())
        self.refresh()

    def apply(self):
        if self.original is not self.grid.state:
            self.status.setText("数据已变化，请关闭后重新打开列管理。")
            return
        cols = self.names()
        order = [self.list.item(i,0).data(ROLE) for i in range(len(cols))]
        old,rows = self.original
        if cols==old and order==list(range(len(old))):
            self.accept()
            return
        new = [[r[j] if j is not None else "" for j in order] for r in rows]
        try:
            check_grid(dict(layout=self.grid.kind,headers=cols,rows=new))
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        removed = [name for j,name in enumerate(old) if j not in order]
        if removed or self.links:
            note = "移除列及其数据 " + "、".join(removed)+"\n" if removed else ""
            note += f"将影响 {len(self.links)} 个关联对象。请核对分析设置后重新计算。确认应用？"
            if QMessageBox.question(self,"确认列修改",note,QMessageBox.StandardButton.Yes|
                    QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        if self.original is not self.grid.state:
            self.status.setText("数据已变化，请重新打开。")
            return
        self.grid.commit(cols,new)
        self.accept()
