"""A staged Prism-style projection of native Column and Grouped rows."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QKeySequence
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QTableWidget,QTableWidgetItem,QApplication,QMessageBox)
from sheet_formats import check_grid,observations


def project(kind,cols,rows):
    if kind not in ("Column","Grouped"):
        raise ValueError("仅用于 Column 和 Grouped")
    levels = {}
    for i,row in enumerate(rows):
        if not any(row):
            continue
        if kind=="Column":
            levels.setdefault("",[]).append(i)
        else:
            if not row[0].strip():
                raise ValueError(f"请先补齐第 {i+1} 行的因素名称")
            levels.setdefault(row[0],[]).append(i)
    if kind=="Column":
        levels = {"":list(range(max(levels.get("",[-1]))+1))}
    if not levels:
        levels["Level 1"] = []
    return levels


def guard(groups,n,levels):
    if groups*n>4096 or groups*n*levels>320000:
        raise ValueError("子列视图过宽，请在常规表格编辑")


class Matrix(QTableWidget):
    def keyPressEvent(self,event):
        if event.matches(QKeySequence.StandardKey.Paste):
            from grid import parse_block
            try:
                self.paste(parse_block(QApplication.clipboard().text()))
            except ValueError as exc:
                self.window().note.setText(str(exc))
            return
        if event.key()==Qt.Key.Key_Delete:
            for cell in self.selectedItems():
                if cell.row()>=2 and cell.column()>0:
                    cell.setText("")
            return
        super().keyPressEvent(event)

    def paste(self,block):
        i,j = self.currentRow(),self.currentColumn()
        if (not block or not block[0] or i<2 or j<1 or i+len(block)>self.rowCount()
                or j+len(block[0])>self.columnCount() or any(len(r)!=len(block[0]) for r in block)):
            raise ValueError("请选择数据区，检查粘贴尺寸，必要时先增加组、水平或重复")
        for y,row in enumerate(block,i):
            for x,v in enumerate(row,j):
                self.item(y,x).setText(v)


class Replicates(QDialog):
    def __init__(self,grid):
        super().__init__(grid)
        self.grid = grid
        self.original = grid.state
        cols,rows = self.original
        self.base = int(grid.kind=="Grouped")
        levels = project(grid.kind,cols,rows)
        self.indices = list(levels.values())
        self.n = max(3,max(map(len,self.indices)))
        guard(len(cols)-self.base,self.n,len(levels))
        self.setWindowTitle("分组与重复   ·   "+grid.kind)
        self.resize(940,450)
        root = QVBoxLayout(self)
        hint = QLabel("双击修改组名或数值，Ctrl+V 粘贴矩形数据。每个 R 对应原表的一行，保留空位。"
                      "\n技术重复请先按实验单位汇总。"+("各组须填齐对应重复。末尾空白重复不保存。" if self.base else "配对分析时，各组相同 R 必须属于同一实验单位。"))
        hint.setWordWrap(True)
        root.addWidget(hint)
        bar = QHBoxLayout()
        root.addLayout(bar)
        for label,fn in (("＋ 组",self.group),("＋ 重复",self.repeat),("＋ 水平",self.level)):
            if fn==self.level and not self.base:
                continue
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False,f=fn:grid.safe(f))
            bar.addWidget(b)
        bar.addStretch()
        self.table = Matrix()
        self.table.setObjectName("dataGrid")
        self.table.horizontalHeader().hide()
        self.table.horizontalHeader().setDefaultSectionSize(82)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        root.addWidget(self.table)
        self.draw(cols[self.base:],list(levels),[[rows[i][self.base:] for i in ids] for ids in self.indices])
        self.note = QLabel("应用后 Ctrl+Z 可撤销整次修改。组的删除与重排请使用列管理。")
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        actions = QHBoxLayout()
        root.addLayout(actions)
        actions.addStretch()
        for name,fn in (("取消",self.reject),("应用",lambda:grid.safe(self.apply))):
            b = QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            actions.addWidget(b)

    def draw(self,groups,levels,data):
        t = self.table
        t.clearSpans()
        t.clear()
        t.setRowCount(len(levels)+2)
        t.setColumnCount(1+self.n*len(groups))
        t.setColumnWidth(0,130)
        def cell(y,x,value,edit=True):
            item = QTableWidgetItem(value)
            if not edit:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if y<2:
                item.setBackground(QColor("#ceeae5" if y==0 else "#edf4f7"))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setItem(y,x,item)
        cell(0,0,"分组",False)
        cell(1,0,self.original[0][0] if self.base else "重复值",False)
        for j,name in enumerate(groups):
            x = 1+j*self.n
            t.setSpan(0,x,1,self.n)
            cell(0,x,name)
            for k in range(self.n):
                cell(1,x+k,f"R{k+1}",False)
        for y,(level,block) in enumerate(zip(levels,data),2):
            cell(y,0,level if self.base else "观测",bool(self.base))
            for k in range(self.n):
                for j in range(len(groups)):
                    cell(y,1+j*self.n+k,block[k][j] if k<len(block) and j<len(block[k]) else "")
        t.setCurrentCell(2,1)

    def read(self):
        t = self.table
        groups = [t.item(0,x).text().strip() for x in range(1,t.columnCount(),self.n)]
        levels = [t.item(y,0).text() for y in range(2,t.rowCount())]
        data = [[[t.item(y,1+j*self.n+k).text() for j in range(len(groups))]
                 for k in range(self.n)] for y in range(2,t.rowCount())]
        return groups,levels,data

    def group(self):
        groups,levels,data = self.read()
        if len(groups)+self.base>=64:
            raise ValueError("最多 64 列")
        guard(len(groups)+1,self.n,len(levels))
        names = self.grid.extend(self.original[0][:self.base]+groups,len(groups)+1+self.base)
        self.draw(names[self.base:],levels,data)
        self.table.setCurrentCell(0,1+len(groups)*self.n)

    def repeat(self):
        groups,levels,data = self.read()
        guard(len(groups),self.n+1,len(levels))
        self.n += 1
        self.draw(groups,levels,data)
        self.table.setCurrentCell(2,self.n)

    def level(self):
        groups,levels,data = self.read()
        guard(len(groups),self.n,len(levels)+1)
        self.indices.append([])
        name = next(f"Level {i}" for i in range(1,len(levels)+2) if f"Level {i}" not in levels)
        self.draw(groups,levels+[name],data+[[]])
        self.table.setCurrentCell(len(levels)+2,0)

    def candidate(self):
        groups,levels,data = self.read()
        if self.base and (any(not s.strip() for s in levels) or len(set(s.strip() for s in levels))!=len(levels)):
            raise ValueError("因素水平须非空且不重复")
        cols = self.original[0][:self.base]+groups
        rows = [[""]*len(cols) for _ in self.original[1]]
        for index,(level,ids,block) in enumerate(zip(levels,self.indices,data)):
            if self.base and not ids and not any(any(v) for v in block):
                if index or level!="Level 1":
                    rows.append([level]+[""]*len(groups))
                continue
            last = max((i for i,v in enumerate(block) if any(v)),default=-1)
            for k,values in enumerate(block):
                row = ([level] if self.base else [])+values
                if k<len(ids):
                    rows[ids[k]] = row
                elif k<=last:
                    if self.base:
                        rows.append(row)
                    else:
                        while len(rows)<=k:
                            rows.append([""]*len(cols))
                        rows[k] = row
        check_grid(dict(layout=self.grid.kind,headers=cols,rows=rows))
        return cols,rows

    def apply(self):
        cols,rows = self.candidate()
        if (cols,rows)!=self.original:
            try:
                observations(dict(layout=self.grid.kind,headers=cols,rows=rows))
            except ValueError as exc:
                if QMessageBox.question(self,"保存未完成数据",str(exc)+"。保存草稿并等待补齐？",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                    return
            if self.original is not self.grid.state:
                raise ValueError("原表已变化，请重新打开")
            self.grid.commit(cols,rows)
        self.accept()
