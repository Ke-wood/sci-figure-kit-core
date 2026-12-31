"""Frozen two-tier headers. All changes go through the original Grid history."""
import csv
import io
from PySide6.QtCore import Qt,QRect,QSignalBlocker
from PySide6.QtGui import QPainter,QColor,QKeySequence
from PySide6.QtWidgets import (QHeaderView,QTableWidget,QTableWidgetItem,
    QMenu,QApplication,QInputDialog,QTableWidgetSelectionRange)
from replicates import project,guard


class GroupHeader(QHeaderView):
    def __init__(self,view):
        super().__init__(Qt.Orientation.Horizontal,view)
        self.table = view
        self.setSectionsClickable(True)
        self.setMinimumSectionSize(46)
        self.setDefaultSectionSize(82)
        self.setFixedHeight(max(62,self.fontMetrics().height()*2+24))
        self.sectionResized.connect(lambda *_:self.viewport().update())

    def paintEvent(self,event):
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        t = self.table
        h = self.height()//2
        for j,name in enumerate(t.groups):
            start = j*t.n
            x = self.sectionViewportPosition(start)
            end = self.sectionViewportPosition(start+t.n-1)+self.sectionSize(start+t.n-1)
            if end<=0 or x>=self.viewport().width():
                continue
            rect = QRect(x,0,end-x-1,h)
            painter.fillRect(rect,QColor("#cce8e4" if j%2==0 else "#dae7f4"))
            painter.setPen(QColor("#154959"))
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,
                self.fontMetrics().elidedText(name,Qt.TextElideMode.ElideMiddle,rect.width()-10))
            for k in range(t.n):
                col = start+k
                r = QRect(self.sectionViewportPosition(col),h,self.sectionSize(col)-1,self.height()-h)
                selected = t.selectionModel().isColumnSelected(col)
                painter.fillRect(r,QColor("#aadbd7" if selected else "#f1f6fa"))
                painter.drawText(r,Qt.AlignmentFlag.AlignCenter,f"R{k+1}")
        painter.end()

    def mousePressEvent(self,event):
        col = self.logicalIndexAt(event.position().toPoint())
        if col>=0 and event.position().y()<self.height()/2 and event.button()==Qt.MouseButton.LeftButton:
            t = self.table
            first = col//t.n*t.n
            t.setCurrentCell(0,first)
            t.setRangeSelected(QTableWidgetSelectionRange(0,first,t.rowCount()-1,first+t.n-1),True)
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self,event):
        col = self.logicalIndexAt(event.position().toPoint())
        if col>=0 and event.position().y()<self.height()/2:
            self.table.grid.rename(self.table.base+col//self.table.n)
            return
        super().mouseDoubleClickEvent(event)


def block(view):
    return [[view.item(i,j).text() if view.item(i,j) else "" for j in range(view.columnCount())]
            for i in range(view.rowCount())]


def batch(view,direction):
    selected = view.selectedRanges()
    if not selected:
        return
    r = selected[0]
    rows = view.state[1] if hasattr(view,"commit") else block(view)
    a,b = r.topRow(),r.leftColumn()
    values = [row[b:r.rightColumn()+1] for row in rows[a:r.bottomRow()+1]]
    if direction=="copy":
        out = io.StringIO()
        csv.writer(out,delimiter="\t",lineterminator="\n").writerows(values)
        QApplication.clipboard().setText(out.getvalue())
        return
    if direction=="value":
        value,ok = QInputDialog.getText(view,"批量填充","写入选区的值")
        if not ok:
            return
    if direction=="down":
        values = [values[0]]*len(values)
    elif direction=="right":
        values = [[row[0]]*len(row) for row in values]
    else:
        values = [[value if direction=="value" else ""]*r.columnCount()]*r.rowCount()
    if hasattr(view,"commit"):
        new = rows.copy()
        for i,row in enumerate(values,a):
            new[i] = rows[i].copy()
            new[i][b:b+len(row)] = row
        view.commit(view.state[0],new)
    else:
        view.write(a,b,values)
    view.clearSelection()
    view.setRangeSelected(r,True)


class Inline(QTableWidget):
    def __init__(self,grid):
        super().__init__(grid)
        self.grid = grid
        self.base = int(grid.kind=="Grouped")
        self.groups = []
        self.n = 3
        self.setObjectName("dataGrid")
        self.setAlternatingRowColors(True)
        self.setHorizontalHeader(GroupHeader(self))
        self.setSelectionMode(self.SelectionMode.ContiguousSelection)
        self.setHorizontalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.itemChanged.connect(self.edit_value)
        self.itemSelectionChanged.connect(grid.itemSelectionChanged.emit)
        self.verticalHeader().sectionDoubleClicked.connect(self.rename_level)

    def sync(self):
        cols,rows = self.grid.state
        levels = project(self.grid.kind,cols,rows)
        n = max(self.n,max(map(len,levels.values())))
        guard(len(cols)-self.base,n,len(levels))
        i,j = max(0,self.currentRow()),max(0,self.currentColumn())
        widths = {(x//self.n,x%self.n):self.columnWidth(x) for x in range(self.columnCount())} if n!=self.n else {}
        self.n,self.groups = n,cols[self.base:]
        self.levels,self.ids = list(levels),list(levels.values())
        with QSignalBlocker(self):
            self.clearContents()
            self.setRowCount(len(levels))
            self.setColumnCount(n*len(self.groups))
            self.setVerticalHeaderLabels(self.levels if self.base else ["观测"])
            for x in range(self.columnCount()):
                if widths:
                    self.setColumnWidth(x,widths.get(divmod(x,n),82))
            for y,ids in enumerate(self.ids):
                for k,idx in enumerate(ids):
                    for g,value in enumerate(rows[idx][self.base:]):
                        if value:
                            self.setItem(y,g*n+k,QTableWidgetItem(value))
            self.setCurrentCell(min(i,self.rowCount()-1),min(j,self.columnCount()-1))
        self.horizontalHeader().viewport().update()

    def rename_level(self,i):
        if not self.base:
            return
        name,ok = QInputDialog.getText(self,"修改因素水平","水平",text=self.levels[i])
        if ok:
            self.grid.safe(lambda:self.set_level(i,name.strip()))

    def set_level(self,i,name):
        if not name or any(x.strip()==name for j,x in enumerate(self.levels) if j!=i):
            raise ValueError("水平须非空且唯一")
        cols,rows = self.grid.state
        new = rows.copy()
        for idx in self.ids[i]:
            new[idx] = [name]+rows[idx][1:]
        if not self.ids[i]:
            new.append([name]+[""]*len(self.groups))
        self.grid.commit(cols,new)

    def add_repeat(self):
        guard(len(self.groups),self.n+1,len(self.levels))
        old = self.n
        widths = [self.columnWidth(i) for i in range(self.columnCount())]
        self.n += 1
        self.sync()
        for x,width in enumerate(widths):
            self.setColumnWidth(x+x//old,width)
        self.setCurrentCell(0,old)

    def write(self,i,j,values):
        if (not values or not values[0] or min(i,j)<0 or i+len(values)>self.rowCount()
                or j+len(values[0])>self.columnCount() or any(len(r)!=len(values[0]) for r in values)):
            raise ValueError("请在子列范围内粘贴等宽数据，必要时先增加重复")
        cols,rows = self.grid.state
        new = rows.copy()
        for y,line in enumerate(values,i):
            ids = self.ids[y].copy()
            for x,value in enumerate(line,j):
                group,k = divmod(x,self.n)
                if k>=len(ids) and not value:
                    continue
                while len(ids)<=k:
                    if self.base:
                        ids.append(len(new))
                        new.append([self.levels[y]]+[""]*len(self.groups))
                    else:
                        ids.append(len(ids))
                        if len(ids)>len(new):
                            new.append([""]*len(cols))
                idx = ids[k]
                new[idx] = new[idx].copy()
                new[idx][self.base+group] = value
        self.grid.commit(cols,new)

    def edit_value(self,item):
        try:
            self.write(item.row(),item.column(),[[item.text()]])
        except ValueError as exc:
            self.sync()
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self,"未修改",str(exc))

    def paste(self):
        from grid import parse_block
        self.write(self.currentRow(),self.currentColumn(),parse_block(QApplication.clipboard().text()))

    def menu(self,pos):
        m = QMenu(self)
        for title,fn in (("增加重复",self.add_repeat),("分组与重复…",self.grid.replicates_dialog),
                         ("清洗选区…",self.grid.cleanup),
                         ("复制",lambda:batch(self,"copy")),
                         ("粘贴数据区",self.paste),("填充选区…",lambda:batch(self,"value")),
                         ("向下填充",lambda:batch(self,"down")),("向右填充",lambda:batch(self,"right")),
                         ("清空",lambda:batch(self,"clear")),("切回原表",self.grid.toggle_inline)):
            m.addAction(title,lambda checked=False,f=fn:self.grid.safe(f))
        m.exec(self.viewport().mapToGlobal(pos))
        m.deleteLater()

    def keyPressEvent(self,event):
        key = QKeySequence.StandardKey
        for shortcut,fn in [(key.Undo,self.grid.step),(key.Redo,lambda:self.grid.step(True)),
                            (key.Copy,lambda:batch(self,"copy")),(key.Paste,self.paste),
                            (key.Delete,lambda:batch(self,"clear"))]:
            if event.matches(shortcut):
                self.grid.safe(fn)
                return
        if event.modifiers()==Qt.KeyboardModifier.ControlModifier:
            if event.key() in (Qt.Key.Key_D,Qt.Key.Key_R):
                self.grid.safe(lambda:batch(self,"down" if event.key()==Qt.Key.Key_D else "right"))
                return
        super().keyPressEvent(event)
