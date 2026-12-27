import csv
import io
from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QComboBox, QFormLayout, QInputDialog,
    QLabel, QLineEdit, QMenu, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
)
from sheet_formats import FORMATS, WIDE, check_grid, headers, layout


class NewSheet(QDialog):
    def __init__(self, parent, name):
        super().__init__(parent)
        self.setWindowTitle("新建数据表")
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.kind = QComboBox()
        self.kind.addItems(FORMATS.keys())
        form.addRow("表名", self.name)
        form.addRow("数据结构", self.kind)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(360)
        form.addRow(self.hint)
        self.kind.currentTextChanged.connect(self.describe)
        self.kind.setCurrentText("Column")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def describe(self, kind):
        cols, hint = FORMATS[kind]
        self.hint.setText(hint+"\n\n"+"   |   ".join(cols)+"\n\n双击列头重命名。右键可含表头粘贴。")


class Grid(QTableWidget):
    edited = Signal()

    def __init__(self, obj):
        super().__init__()
        self.kind = layout(obj)
        self.past, self.future = [], []
        self.state = (headers(obj),obj["rows"])
        self.render()
        self.itemChanged.connect(self.cell)
        self.horizontalHeader().sectionDoubleClicked.connect(self.rename)
        self.setSelectionMode(QTableWidget.SelectionMode.ContiguousSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)

    def render(self):
        cols, rows = self.state
        i,j = max(0,self.currentRow()), max(0,self.currentColumn())
        with QSignalBlocker(self):
            self.clearContents()
            self.setColumnCount(len(cols))
            self.setRowCount(len(rows))
            self.setHorizontalHeaderLabels(cols)
            self.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.Stretch if len(cols)<=4 else QHeaderView.ResizeMode.Interactive)
            for y,row in enumerate(rows):
                for x,v in enumerate(row):
                    if v or len(rows)*len(cols)<=1000:
                        self.setItem(y,x,QTableWidgetItem(v))
            self.setCurrentCell(min(i,len(rows)-1),min(j,len(cols)-1))

    def commit(self, cols, rows, redraw=True):
        if (cols,rows) == self.state:
            return
        check_grid(dict(layout=self.kind,headers=cols,rows=rows))
        self.past = self.past[-49:] + [self.state]
        self.future.clear()
        self.state = cols,rows
        if redraw:
            self.render()
        self.edited.emit()

    def cell(self,item):
        cols, rows = self.state
        new = rows.copy()
        i = item.row()
        new[i] = rows[i].copy()
        new[i][item.column()] = item.text()
        self.commit(cols,new,False)

    def step(self,redo=False):
        source,dest = (self.future,self.past) if redo else (self.past,self.future)
        if source:
            dest.append(self.state)
            self.state = source.pop()
            self.render()
            self.edited.emit()

    def rename(self,j):
        cols,rows = self.state
        value,ok = QInputDialog.getText(self,"修改列名","列名",text=cols[j])
        if ok:
            new = cols.copy()
            new[j] = value.strip()
            self.safe(lambda: self.commit(new,rows))

    def paste_text(self,text,with_header=False):
        block = list(csv.reader(io.StringIO(text),delimiter="\t",strict=True))
        if not block:
            return
        cols,rows = self.state
        if with_header:
            cols = [v.strip() for v in block.pop(0)]
            if not block or any(len(r)!=len(cols) for r in block):
                raise ValueError("需要表头及等宽数据行")
            self.commit(cols,block)
            return
        i,j = max(0,self.currentRow()),max(0,self.currentColumn())
        width = max(map(len,block))
        ncol = max(len(cols),j+width)
        if ncol>64 or (self.kind not in WIDE and ncol>2) or i+len(block)>5000:
            raise ValueError("超出当前表格允许的行列数")
        cols = self.extend(cols,ncol)
        new = [r+[""]*(ncol-len(r)) for r in rows]
        new.extend([[""]*ncol for _ in range(i+len(block)-len(rows))])
        for k,row in enumerate(block,i):
            new[k][j:j+width] = row+[""]*(width-len(row))
        self.commit(cols,new)

    @staticmethod
    def extend(cols,size):
        result = cols.copy()
        i = 1
        while len(result)<size:
            if f"group {i}" not in [c.casefold() for c in result]:
                result.append(f"Group {i}")
            i += 1
        return result

    def selection(self,clear=False):
        ranges = self.selectedRanges()
        if not ranges:
            return
        r = ranges[0]
        cols,rows = self.state
        new = rows.copy()
        out = io.StringIO()
        writer = csv.writer(out,delimiter="\t",lineterminator="\n")
        for i in range(r.topRow(),r.bottomRow()+1):
            cells = rows[i][r.leftColumn():r.rightColumn()+1]
            if clear:
                new[i] = rows[i].copy()
                new[i][r.leftColumn():r.rightColumn()+1] = [""]*len(cells)
            else:
                writer.writerow(cells)
        if clear:
            self.commit(cols,new)
        else:
            QApplication.clipboard().setText(out.getvalue())

    def resize_grid(self,op):
        cols,rows = self.state
        i,j = self.currentRow(),self.currentColumn()
        if op == "insert":
            self.commit(cols,rows[:i]+[[""]*len(cols)]+rows[i:])
        elif op == "append":
            self.commit(cols,rows+[[""]*len(cols)])
        elif op == "drop":
            self.commit(cols,rows[:i]+rows[i+1:])
        elif op == "add":
            self.commit(self.extend(cols,len(cols)+1),[r+[""] for r in rows])
        elif op == "remove":
            if j==0 and self.kind in ("Grouped","Matrix"):
                raise ValueError("请保留首列标签")
            self.commit(cols[:j]+cols[j+1:],[r[:j]+r[j+1:] for r in rows])

    def paste_all(self):
        if any(v for row in self.state[1] for v in row):
            if QMessageBox.question(self,"替换数据","用剪贴板内容替换整个表及列名？可撤销。",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        self.paste_text(QApplication.clipboard().text(),True)

    def safe(self,fn):
        try:
            fn()
        except (ValueError,csv.Error) as exc:
            QMessageBox.warning(self,"表格未更改",str(exc))

    def menu(self,pos):
        menu = QMenu(self)
        for label, fn in [("撤销  Ctrl+Z", self.step),("重做  Ctrl+Y",lambda:self.step(True)),
                          ("复制  Ctrl+C", self.selection),("粘贴  Ctrl+V",lambda:self.paste_text(QApplication.clipboard().text())),
                          ("含表头粘贴并替换整表",self.paste_all),("清空选区",lambda:self.selection(True)),
                          ("插入行",lambda:self.resize_grid("insert")),("追加行",lambda:self.resize_grid("append")),
                          ("移除当前行",lambda:self.resize_grid("drop"))]:
            menu.addAction(label, lambda checked=False,f=fn:self.safe(f))
        if self.kind in WIDE:
            menu.addAction("追加列",lambda:self.safe(lambda:self.resize_grid("add")))
            menu.addAction("移除当前列",lambda:self.safe(lambda:self.resize_grid("remove")))
        menu.exec(self.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def keyPressEvent(self,event):
        key = QKeySequence.StandardKey
        for shortcut,fn in [(key.Undo,self.step),(key.Redo,lambda:self.step(True)),
                            (key.Copy,self.selection),(key.Paste,lambda:self.paste_text(QApplication.clipboard().text())),
                            (key.Delete,lambda:self.selection(True))]:
            if event.matches(shortcut):
                self.safe(fn)
                return
        super().keyPressEvent(event)
